"""Fail-closed raw MethodSpec proof; synthetic projection, not game evidence."""
import copy
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

try:
    from . import cuphead_arm11_aot as aot
    from . import cuphead_collision_layout as collision
    from . import test_cuphead_fixed_time as arm
except ImportError:
    import cuphead_arm11_aot as aot
    import cuphead_collision_layout as collision
    import test_cuphead_fixed_time as arm

HERE = Path(__file__).resolve().parent
NATIVE = HERE/"native"
GAME = "Assembly-CSharp.dll"
ROOT = 0x06003dae
GO = "0x01000012"
PLATFORM = aot.RAYCAST_PLATFORM_TARGET
# Synthetic validation input representing the deliberately selected test type.
# This is never supplied as missing scope for the retained game audit.
INST = bytes.fromhex("0a011290f0")


def tab(name,row):
    return NS(table=NS(name=name),row=row)


def table(rows):
    return NS(rows=rows)


def at(rid,row):
    return [None]*(rid-1)+[row]


def scope_operand():
    return dict(kind="metadata_token",table="MethodSpec",rid=0x88,symbol="GetComponent",
                declaring_symbol="UnityEngine.GameObject::GetComponent",scope_assembly="UnityEngine.CoreModule",
                scope_public_key_token="",signature_hex="3001001e00",instantiation_hex=INST.hex())


def raw_fixture():
    original_site = [
        ("ldloc.s", "local(0x0014)", NS(index=20), "1114"),
        ("callvirt", scope_operand(), NS(value=0x2b000088), "6f8800002b"),
        ("stloc.s", "local(0x0015)", NS(index=21), "1315"),
        ("ret", None, None, "2a"),
    ]
    annotated = []
    il = []
    offset = 100
    for opcode,decoded,raw,code in original_site:
        annotated.append(dict(offset=offset,opcode=opcode,operand=decoded,bytes=code))
        il.append(NS(offset=offset,opcode=NS(name=opcode),operand=raw,get_bytes=lambda code=code:bytes.fromhex(code)))
        offset += len(bytes.fromhex(code))
    local_sig = b"\x07\x00"  # Any matched signature; the lowering fixture tests typed locals independently.
    method = NS(Name="HandleRaycasts", Rva=50, Signature=bytes.fromhex("200001"))
    motor = NS(TypeNamespace="",TypeName="LevelPlayerMotor",MethodList=[NS(row=method)])
    platform = NS(TypeNamespace="",TypeName="LevelPlatform")
    types = at(0xa1f,motor)
    types[0x43c-1] = platform
    reference = NS(Name="UnityEngine.CoreModule",PublicKey=b"")
    receiver = NS(TypeNamespace="UnityEngine",TypeName="GameObject",ResolutionScope=tab("AssemblyRef",reference))
    member = NS(Name="GetComponent",Signature=bytes.fromhex("3001001e00"),Class=tab("TypeRef",receiver))
    spec = NS(Instantiation=INST,Method=tab("MemberRef",member))
    game = NS(Assembly=table([NS(Name="Assembly-CSharp")]),TypeDef=table(types),MethodDef=table(at(0x3dae,method)),
              MethodSpec=table(at(0x88,spec)),StandAloneSig=table([NS(Signature=local_sig)]))
    getter = NS(Name="GetComponent",Signature=bytes.fromhex("3001001e00"),Flags=NS(mdStatic=False))
    gameobject = NS(TypeNamespace="UnityEngine",TypeName="GameObject",MethodList=[NS(row=getter)])
    core = NS(MethodDef=table(at(0x46a,getter)),TypeDef=table(at(0x3c,gameobject)))
    metadata = NS(game=NS(net=NS(mdtables=game)),resolve_ref=lambda *_:(core,gameobject,"UnityEngine.CoreModule"),
                  close=lambda:None)
    body = NS(instructions=il,local_var_sig_tok=NS(table=0x11,rid=1))
    record = dict(assembly=GAME,metadata_token="0x06003dae",declaring_type_token="0x02000a1f",type="LevelPlayerMotor",
                  name="HandleRaycasts",signature_hex="200001",body_status="decoded",exception_handlers=[],rva=50,
                  local_signature_hex=local_sig.hex(),instructions=annotated)
    return metadata,body,record


def prove_fixture(metadata,body,record):
    with patch.object(collision,"Metadata",return_value=metadata), \
         patch.object(collision,"_DnfileMethodBodyReader",return_value=None), \
         patch.object(collision,"CilMethodBody",return_value=body):
        return aot.prove_raycast_platform_getcomponent(Path("test-only-fixture.dll"),record)


class RaycastPlatformMethodSpecTests(unittest.TestCase):
    def test_raw_gate_rejects_wrong_scope_type_or_stale_canonical_operand(self):
        metadata,body,record = raw_fixture()
        proof = prove_fixture(metadata,body,record)
        self.assertEqual(proof,{"offset":102,"target":PLATFORM,"instantiation_hex":INST.hex()})
        spec = metadata.game.net.mdtables.MethodSpec.rows[0x88-1]
        spec.Method.row.Class.row.ResolutionScope.row.Name = "Lookalike"
        with self.assertRaisesRegex(aot.Unsupported,"wrong AssemblyRef"):
            prove_fixture(metadata,body,record)
        spec.Method.row.Class.row.ResolutionScope.row.Name = "UnityEngine.CoreModule"
        spec.Instantiation = bytes.fromhex("0a011290f1")  # TypeRef not local TypeDef.
        with self.assertRaisesRegex(aot.Unsupported,"expected a local"):
            prove_fixture(metadata,body,record)
        spec.Instantiation = INST
        original = metadata.resolve_ref
        metadata.resolve_ref = lambda *_:(original()[0],original()[1],"UnityEngine.OtherModule")
        with self.assertRaisesRegex(aot.Unsupported,"not a GameObject receiver"):
            prove_fixture(metadata,body,record)
        metadata.resolve_ref = original
        record["instructions"][1]["operand"].pop("instantiation_hex")
        with self.assertRaisesRegex(aot.Unsupported,"freshly and exactly scoped"):
            prove_fixture(metadata,body,record)
        record["instructions"][1]["operand"] = scope_operand()
        body.instructions[1].operand.value = 0x2b000089
        with self.assertRaisesRegex(aot.Unsupported,"call site is not unique"):
            prove_fixture(metadata,body,record)

    def test_synthetic_raw_proof_drives_checked_arm11_registry_lookup(self):
        cc = os.getenv("ARM11_CC")
        if not cc:
            self.skipTest("set ARM11_CC")
        metadata,body,record = raw_fixture()
        proof = prove_fixture(metadata,body,record)
        def field(rid,name):
            return dict(kind="metadata_token",table="Field",rid=rid,symbol="LevelPlayerMotor::"+name,
                        declaring_type_token="0x02000a1f")
        # Fully synthetic probe exercises the actual typed lowering and native
        # registry dispatch. No original audit is altered or supplied here.
        go, result = field(0xff00,"fixtureOwner"), field(0xff01,"fixtureResult")
        ops = [("ldarg.0",None),("ldfld",go),("stloc.s",20),("ldloc.s",20),("callvirt",scope_operand()),
               ("stloc.s",21),("ldarg.0",None),("ldloc.s",21),("stfld",result),("ret",None)]
        fixture = dict(record,init_locals=False,local_signature_hex="0716"+"08"*20+"12491290f0",
                       instructions=[dict(opcode=op,operand=value,offset=98+i) for i,(op,value) in enumerate(ops)])
        fields = {f"0x04{op['rid']:06x}":dict(owner="LevelPlayerMotor",owner_token="0x02000a1f",symbol=op["symbol"],
                                             object_size=8,offset=off,signature_hex=sig)
                  for op,off,sig in ((go,0,"061249"),(result,4,"061290f0"))}
        opts = dict(fields=fields,ref_types={"0x02000a1f":"LevelPlayerMotor",GO:"UnityEngine.GameObject",PLATFORM:"LevelPlatform"},
                    external_types={GO:"UnityEngine.GameObject"},unity_registry=True,arena_ref_writes=True)
        # Generic fallback must not make a missing proof look successful.
        unproven=copy.deepcopy(fixture)
        unproven["instructions"][4]["operand"]["declaring_symbol"]="UnityEngine.Component::GetComponent"
        with self.assertRaisesRegex(aot.Unsupported,"requires exact fresh original raw metadata"):
            aot.emit_c({ROOT:unproven},[ROOT],**opts)
        aot.emit_c({ROOT:fixture},[ROOT],raycast_platform_proof=proof,**opts)
        # The original caller guards its lookup and merges the nil path
        # with the platform result before writing local 21.
        # The first conditional computes a null flag; the following six
        # operations exercise the same branch shape as the original method.
        pairs = [("ldarg.0",None),("ldfld",go),("stloc.s",20),("ldloc.s",20),
                 ("brtrue",207),("ldc.i4.1",None),("br",208),("ldc.i4.0",None),
                 ("brfalse",211),("ldnull",None),("br",213),("ldloc.s",20),("callvirt",scope_operand()),
                 ("stloc.s",21),("ldarg.0",None),("ldloc.s",21),("stfld",result),("ret",None)]
        joined=dict(fixture,instructions=[dict(opcode=op,operand=arg,offset=200+i)
                                          for i,(op,arg) in enumerate(pairs)])
        join_proof=dict(proof,offset=212)
        source=aot.emit_c({ROOT:joined},[ROOT],raycast_platform_proof=join_proof,**opts)
        self.assertIn("\n    p_0 = 0;\n",source)
        bad=copy.deepcopy(joined)
        bad["instructions"][8]["opcode"]="brtrue"
        with self.assertRaisesRegex(aot.Unsupported,"inconsistent stack type at merge"):
            aot.emit_c({ROOT:bad},[ROOT],raycast_platform_proof=join_proof,**opts)
        with tempfile.TemporaryDirectory() as temp:
            work,compiler=Path(temp),shlex.split(cc)
            aot.compile_object(source,work/"platform.o",compiler)
            (work/"main.c").write_text("""
#include <stdint.h>
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#define CHECK(p) do {if (!(p)) return __LINE__;} while (0)
#define GO 0x02fffff9u
#define PLATFORM 0x0200043cu
static _Alignas(8) unsigned char arena[512];
extern void cup_aot_06003dae(unsigned char *);
int main(void) {
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    unsigned char *motor=cup_rt_new(0x02000a1fu,8), *owner=cup_rt_new(GO,4), *other=cup_rt_new(GO,4);
    unsigned char *platform=cup_rt_new(PLATFORM,4);
    CHECK(motor && owner && other && platform && cup_u_register(owner,owner) && cup_u_register(other,other)
          && cup_u_register(platform,owner));
    CHECK(cup_rt_store_ref(motor,owner,GO));
    cup_aot_06003dae(motor);
    CHECK(((uint32_t *)motor)[1]==(uint32_t)(uintptr_t)platform);
    CHECK(cup_rt_store_ref(motor,0,GO));
    cup_aot_06003dae(motor);
    CHECK(((uint32_t *)motor)[1]==0u);
    CHECK(cup_rt_store_ref(motor,owner,GO));
    cup_aot_06003dae(motor);
    CHECK(((uint32_t *)motor)[1]==(uint32_t)(uintptr_t)platform);
    CHECK(cup_rt_store_ref(motor,other,GO));
    cup_aot_06003dae(motor);
    CHECK(((uint32_t *)motor)[1]==0u);
    return 0;
}
""")
            (work/"test.ld").write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*compiler,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                            "-ffreestanding","-fno-sanitize=all","-nostdlib","-O2",f"-I{NATIVE}",
                            f"-Wl,-e,main,-T,{work/'test.ld'}",str(work/"platform.o"),str(work/"main.c"),
                            *[str(NATIVE/n) for n in ("cuphead_object_arena.c","cuphead_unity_objects.c")],
                            "-o",str(work/"test.elf")],check=True)
            arm.FixedTimeTests.run_elf(self,work/"test.elf")
