"""Check the exact original Awake shape and its required opaque GUI state provider."""
import copy
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

try:
    from . import cuphead_arm11_aot as aot
    from . import test_cuphead_fixed_time as arm
except ImportError:
    import cuphead_arm11_aot as aot
    import test_cuphead_fixed_time as arm

GAME = "Assembly-CSharp.dll"
PLAYER, BASE, CTRL, CONCRETE = "0x02000ac9","0x0200035c","0x020009d2","0x02000a1d"
ROOT, BASE_AWAKE = aot.PLAYER_INPUT_AWAKE,aot.PLAYER_INPUT_BASE_AWAKE
TYPES = {PLAYER:"PlayerInput",BASE:"AbstractMonoBehaviour",CTRL:"AbstractPlayerController",
         CONCRETE:"LevelPlayerController"}
FIELDS = {"0x040048b7":dict(owner=TYPES[PLAYER],owner_token=PLAYER,symbol="PlayerInput::player",
                           signature_hex="0612a748",object_size=4,offset=0)}
PREFIXES = {PLAYER:BASE, CONCRETE:CTRL}


def synthetic_records():
    member=dict(kind="metadata_token",table="MemberRef",rid=0x429,
                symbol="UnityEngine.MonoBehaviour::set_useGUILayout",signature_hex="20010102",
                scope_assembly="UnityEngine.CoreModule",scope_public_key_token="")
    spec=dict(kind="metadata_token",table="MethodSpec",rid=0x21b,
              symbol="GetComponent",declaring_symbol="UnityEngine.Component::GetComponent",
              signature_hex="3001001e00",scope_assembly="UnityEngine.CoreModule",scope_public_key_token="",
              instantiation_hex="0a0112a748")
    edge=dict(kind="metadata_token",table="MethodDef",rid=0x95f,symbol="AbstractMonoBehaviour::Awake")
    store=dict(kind="metadata_token",table="Field",rid=0x48b7,symbol="PlayerInput::player",declaring_type_token=PLAYER)
    def record(owner,ops):
        return dict(assembly=GAME,type=TYPES[owner],name="Awake",signature_hex="200001",is_static=False,
                    is_virtual=True,body_status="decoded", exception_handlers=[],declaring_type_token=owner,
                    instructions=[dict(opcode=op,operand=arg,offset=i) for i,(op,arg) in enumerate(ops)])
    return {
        ROOT:record(PLAYER,[("ldarg.0",None),("call",edge),("ldarg.0",None),("ldarg.0",None),
                            ("call",spec),("stfld",store),("ret",None)]),
        BASE_AWAKE:record(BASE,[("ldarg.0",None),("ldc.i4.0",None),("call",member),("ret",None)]),
    }


class PlayerInputAwakeTests(unittest.TestCase):
    def run_awake_object(self, obj, cc):
        native=Path(__file__).resolve().with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp)
            (work/"main.c").write_text("""
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
static _Alignas(8) unsigned char arena[512];
extern void cup_aot_06004247(unsigned char *);
#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
int main(void) {
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4), *away=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *input=cup_rt_new(0x02000ac9u,4), *player=cup_rt_new(0x02000a1du,4);
    unsigned char *wrong=cup_rt_new(0x02000a1du,4);
    CHECK(owner && away && input && player && wrong);
    CHECK(cup_u_register(owner,owner) && cup_u_register(away,away) && cup_u_register(input,owner)
        && cup_u_register(player,owner) && cup_u_register(wrong,away));
    if (REJECT) {
        cup_aot_06004247(input);
        return 99;
    }
    uint32_t use=9;
    CHECK(cup_u_publish_monobehaviour_provenance(input));
    CHECK(!cup_u_read_monobehaviour_use_gui_layout(input,&use) && use==9);
    CHECK(cup_u_set_monobehaviour_use_gui_layout(input,1));
    cup_aot_06004247(input);
    CHECK(cup_u_read_monobehaviour_use_gui_layout(input,&use) && use==0);
    CHECK(*(uint32_t *)input==(uint32_t)(uintptr_t)player);
    CHECK(cup_u_finalize_destroy(player));
    cup_aot_06004247(input);
    CHECK(*(uint32_t *)input==0u);
    return 0;
}
""")
            (work/"test.ld").write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            from unicorn import UcError, UC_ERR_INSN_INVALID
            for reject in (0,1):
                exe=work/f"test{reject}.elf"
                subprocess.run([*shlex.split(cc),"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                                "-ffreestanding","-fno-sanitize=all","-nostdlib","-O2",f"-I{native}",
                                f"-Wl,-e,main,-T,{work/'test.ld'}",f"-DREJECT={reject}",str(obj),
                                str(work/"main.c"),str(native/"cuphead_object_arena.c"),
                                str(native/"cuphead_unity_objects.c"),"-o",str(exe)],check=True,capture_output=True)
                if reject:
                    with self.assertRaises(UcError) as trapped:
                        arm.FixedTimeTests.run_elf(self,exe)
                    self.assertEqual(trapped.exception.errno,UC_ERR_INSN_INVALID)
                else:
                    arm.FixedTimeTests.run_elf(self,exe)

    def test_scoped_fixture_emits_provider_and_checked_lookup(self):
        records=synthetic_records()
        proof=aot.check_player_input_awake_sites(records,TYPES)
        self.assertEqual(proof,(2,4))
        options=dict(fields=FIELDS,ref_types=TYPES,base_prefixes=PREFIXES,unity_registry=True,arena_ref_writes=True)
        source=aot.emit_c(records,[ROOT],player_input_awake_proof=proof,**options)
        self.assertIn("if (!cup_u_set_monobehaviour_use_gui_layout(self,",source)
        self.assertIn("cup_u_get_component(self, cup_match_020009d2)",source)
        with self.assertRaisesRegex(aot.Unsupported,"requires a same-module MethodDef"):
            aot.emit_c(records,[ROOT],**options)
        broken=copy.deepcopy(records)
        broken[ROOT]["instructions"][4]["operand"]["scope_public_key_token"]="b77a5c561934e089"
        with self.assertRaisesRegex(aot.Unsupported,"scoped setter"):
            aot.emit_c(broken,[ROOT],player_input_awake_proof=proof,**options)
        broken=copy.deepcopy(records)
        broken[BASE_AWAKE]["instructions"][1]["opcode"]="ldc.i4.1"
        with self.assertRaisesRegex(aot.Unsupported,"virtual managed base changed"):
            aot.emit_c(broken,[ROOT],player_input_awake_proof=proof,**options)
        cc=os.getenv("ARM11_CC")
        if cc:
            with tempfile.TemporaryDirectory() as temp:
                obj=Path(temp)/"awake.o"
                aot.compile_object(source,obj,shlex.split(cc))
                self.assertEqual(obj.read_bytes()[18:20],b"\x28\x00")
                self.run_awake_object(obj,cc)

    def test_fresh_original_compiler_cli(self):
        audit, dll, cc=(os.getenv(k) for k in ("CUPHEAD_PRIVATE_AUDIT","CUPHEAD_ORIGINAL_GAME_ASSEMBLY","ARM11_CC"))
        if not all((audit,dll,cc)):
            self.skipTest("requires fresh private canonical audit, original raw DLL and ARM11_CC")
        folder=Path(audit)
        index=folder/"CUPHEAD-MANAGED-TYPE-INDEX.json"
        methods=folder/"CUPHEAD-MANAGED-METHODS.jsonl"
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp)
            layout, obj=work/"layout.json",work/"awake.o"
            layout.write_text(json.dumps(dict(assembly=GAME,fields=FIELDS,ref_types=TYPES,
                              base_prefixes=PREFIXES,unity_registry=True,arena_ref_writes=True,
                              player_input_awake=True)))
            subprocess.run([sys.executable,str(Path(__file__).resolve().parents[1]/"builder_cli.py"),"cuphead","arm11-aot",
                            str(methods),"--type-index",str(index),"--layout",str(layout),"--original-game-assembly",dll,
                            "--method",hex(ROOT),"--cc",cc,"--output",str(obj)],check=True,capture_output=True)
            self.assertEqual(obj.read_bytes()[18:20],b"\x28\x00")
            self.run_awake_object(obj,cc)
