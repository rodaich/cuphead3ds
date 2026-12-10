"""Prove and exercise only the original OnGrounded site's typed platform lookup shape."""
import copy
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from .test_cuphead_raycast_platform_methodspec import (aot, arm, collision, patch, NS, raw_fixture,
                                                           scope_operand, NATIVE, GAME, GO, PLATFORM)
except ImportError:
    from test_cuphead_raycast_platform_methodspec import (aot, arm, collision, patch, NS, raw_fixture,
                                                          scope_operand, NATIVE, GAME, GO, PLATFORM)
ROOT=0x06003db0
MOTOR="0x02000a1f"


def fixture():
    md,ray_body,ray=raw_fixture()
    rt=md.game.net.mdtables
    model=NS(Name="OnGrounded",Rva=90,Signature=bytes.fromhex("200001"))
    rt.MethodDef.rows.extend([None,model])
    rt.TypeDef.rows[0xa1f-1].MethodList.append(NS(row=model))
    rt.StandAloneSig.rows.append(NS(Signature=bytes.fromhex("07011290f0")))
    raw=[("ldarg.0",None,None,"02")]
    bindings={}
    for (rid,symbol,owner), sig in zip(aot.GROUNDED_PLATFORM_FIELDS,("0612a8b4","0612a8b8","061249")):
        raw.append(("ldfld",dict(kind="metadata_token",table="Field",rid=rid,symbol=symbol,
                                  declaring_type_token=owner),NS(value=0x04000000|rid),
                    "7b"+(0x04000000|rid).to_bytes(4,"little").hex()))
        bindings[f"0x04{rid:06x}"]=dict(owner=symbol.split("::")[0],owner_token=owner,symbol=symbol,
                                        offset=0,object_size=8 if owner==MOTOR else 4,signature_hex=sig)
    raw.extend([("callvirt",scope_operand(),NS(value=0x2b000088),"6f8800002b"),("stloc.0",None,None,"0a"),
                ("ret",None,None,"2a")])
    ins=[]; native=[]; offset=200
    for name, arg, op, bs in raw:
        ins.append(dict(offset=offset,opcode=name,operand=arg,bytes=bs))
        native.append(NS(offset=offset,opcode=NS(name=name),operand=op,get_bytes=lambda bs=bs:bytes.fromhex(bs)))
        offset+=len(bytes.fromhex(bs))
    body=NS(instructions=native,local_var_sig_tok=NS(table=0x11,rid=2),exception_handlers=[])
    decoded=dict(ray,metadata_token="0x06003db0",name="OnGrounded",rva=90,
                 local_signature_hex="07011290f0",instructions=ins)
    return md,ray_body,ray,body,decoded,bindings


def authenticate(md,ray_body,ray,body,decoded):
    with patch.object(collision,"Metadata",return_value=md),          patch.object(collision,"_DnfileMethodBodyReader",return_value=None),          patch.object(collision,"CilMethodBody",side_effect=[ray_body,body]):
        return aot.prove_raycast_platform_getcomponent(Path("mock-tests-only.dll"),ray,decoded)


class OnGroundedPlatformTests(unittest.TestCase):
    def test_untouched_original_grounded_query(self):
        audit,dll=(os.getenv(k) for k in ("CUPHEAD_PRIVATE_AUDIT","CUPHEAD_ORIGINAL_GAME_ASSEMBLY"))
        if not (audit and dll):
            self.skipTest("fresh original managed audit and raw DLL required")
        data=aot.read_methods(Path(audit)/"CUPHEAD-MANAGED-METHODS.jsonl",GAME)
        proof=aot.prove_raycast_platform_getcomponent(Path(dll),data[0x06003dae],data[ROOT])
        self.assertGreater(proof["grounded_offset"],proof["offset"])

    def test_raw_gate_checks_the_inline_receiver_and_local(self):
        md,rb,ray,body,record,_=fixture()
        proof=authenticate(md,rb,ray,body,record)
        self.assertEqual(proof["grounded_offset"],216)
        altered=copy.deepcopy(record)
        altered["instructions"][3]["operand"]["rid"]=0x4545
        with self.assertRaisesRegex(aot.Unsupported,"inline GameObject receiver"):
            authenticate(md,rb,ray,body,altered)
        altered=copy.deepcopy(record)
        altered["local_signature_hex"]="070108"
        with self.assertRaisesRegex(aot.Unsupported,"untouched original OnGrounded"):
            authenticate(md,rb,ray,body,altered)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_arm11_inline_chain_hit_then_lookup_miss(self):
        md,rb,ray,body,record,fields=fixture()
        proof=authenticate(md,rb,ray,body,record)
        opts=dict(fields=fields,ref_types={MOTOR:"LevelPlayerMotor",GO:"UnityEngine.GameObject",PLATFORM:"LevelPlatform",
                                       "0x02000a2d":"DirectionManager","0x02000a2e":"Hit"},
                  external_types={GO:"UnityEngine.GameObject"},unity_registry=True,arena_ref_writes=True)
        rid=0xffee
        field=dict(kind="metadata_token",table="Field",rid=rid,symbol="LevelPlayerMotor::fixtureResult",declaring_type_token=MOTOR)
        fields[f"0x04{rid:06x}"]=dict(owner="LevelPlayerMotor",owner_token=MOTOR,symbol=field["symbol"],
                                     offset=4,object_size=8,signature_hex="061290f0")
        record=dict(record,instructions=record["instructions"][:-1]+[
            dict(offset=j,opcode=o,operand=a) for j,(o,a) in enumerate(
                (("ldarg.0",None),("ldloc.0",None),("stfld",field),("ret",None)),300)])
        without={k:v for k,v in proof.items() if k!="grounded_offset"}
        with self.assertRaisesRegex(aot.Unsupported,"requires exact fresh original raw metadata proof"):
            aot.emit_c({ROOT:record},[ROOT],raycast_platform_proof=without,**opts)
        src=aot.emit_c({ROOT:record},[ROOT],raycast_platform_proof=proof,**opts)
        cc=shlex.split(os.environ["ARM11_CC"])
        with tempfile.TemporaryDirectory() as temp:
            w=Path(temp); obj=w/"g.o"
            aot.compile_object(src,obj,cc)
            (w/"main.c").write_text("""
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_create.h"
static _Alignas(8) unsigned char arena[512];
extern void cup_aot_06003db0(unsigned char *);
#define CHECK(x) do { if (!(x)) return __LINE__; } while(0)
int main(void) {
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    unsigned char *m=cup_rt_new(0x02000a1fu,8), *d=cup_rt_new(0x02000a2du,4), *h=cup_rt_new(0x02000a2eu,4);
    unsigned char *go=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4), *p=cup_rt_new(0x0200043cu,4);
    CHECK(m && d && h && go && p);
    CHECK(cup_u_register(go,go) && cup_u_register(p,go));
    CHECK(cup_rt_store_ref(m,d,0x02000a2du) && cup_rt_store_ref(d,h,0x02000a2eu)
          && cup_rt_store_ref(h,go,CUP_NATIVE_GAMEOBJECT));
    cup_aot_06003db0(m);
    CHECK(((uint32_t *)m)[1]==(uint32_t)(uintptr_t)p);
    CHECK(cup_u_finalize_destroy(p));
    cup_aot_06003db0(m);
    CHECK(((uint32_t *)m)[1]==0);
    return 0;
}
""")
            ld=w/"test.ld"; ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            elf=w/"test.elf"
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                            "-nostdlib","-O2",f"-I{NATIVE}",f"-Wl,-e,main,-T,{ld}",str(w/"main.c"),str(obj),
                            str(NATIVE/"cuphead_object_arena.c"),str(NATIVE/"cuphead_unity_objects.c"),
                            "-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)
