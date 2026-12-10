"""Test exact CreatePlayers CIL Boolean static read, not a scene or a play test."""
import copy
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from . import cuphead_arm11_aot as aot, cuphead_player_find_binding as bind
    from . import test_cuphead_fixed_time as arm
except ImportError:
    import cuphead_arm11_aot as aot
    import cuphead_player_find_binding as bind
    import test_cuphead_fixed_time as arm

LEVEL = "0x02000491"
MARKER = dict(kind="metadata_token",table="Field",rid=1,declaring_type_token=LEVEL,symbol="Level::testMarker")
MP = dict(kind="metadata_token",table="Field",rid=0x48c2,declaring_type_token="0x02000acb",symbol="PlayerManager::Multiplayer")
ALLOW = dict(kind="metadata_token",table="Field",rid=0x1bfb,declaring_type_token=LEVEL,symbol="Level::allowMultiplayer")


def ins(offset, opcode, operand=None):
    return dict(offset=offset,opcode=opcode,operand=operand)


def fixture():
    code = [ins(0x4b79d,"ldsfld",MP),ins(0x4b7a2,"brfalse",0x4b8b1),
            ins(0x4b7a7,"ldarg.0"),ins(0x4b7a8,"ldfld",ALLOW),ins(0x4b7ad,"brfalse",0x4b8b1),
            ins(0x4b7b2,"ldarg.0"),ins(0x4b7b3,"ldc.i4.1"),ins(0x4b7b4,"stfld",MARKER),
            ins(0x4b7b9,"ret"),ins(0x4b8b1,"ldarg.0"),ins(0x4b8b2,"ldc.i4.0"),
            ins(0x4b8b3,"stfld",MARKER),ins(0x4b8b8,"ret")]
    fields={f"0x0400{field['rid']:04x}":dict(owner="Level",owner_token=LEVEL,
               symbol=field["symbol"],offset=offset,object_size=8,signature_hex=sig)
            for field,offset,sig in ((MARKER,0,"0608"),(ALLOW,4,"0602"))}
    record=dict(assembly=bind.GAME,type="Level",name="CreatePlayers",declaring_type_token=LEVEL,
                is_static=False,signature_hex="200001",body_status="decoded",exception_handlers=[],instructions=code)
    options=dict(fields=fields,ref_types={LEVEL:"Level","0x020009d2":"AbstractPlayerController"},unity_registry=True)
    proof=dict(original_find_player_controllers_verified=True,controller_type=0x020009d2,call_offset=25,
               multiplayer_read=dict(offset=0x4b79d,field=0x040048c2,solo_branch=0x4b8b1))
    return {bind.ROOT:record},options,proof


class PlayerModeTests(unittest.TestCase):
    def test_only_verified_original_site(self):
        methods,options,proof=fixture()
        code=methods[bind.ROOT]["instructions"]
        self.assertEqual(bind.multiplayer_branch(code),0)
        changed=copy.deepcopy(code)
        changed[4]["operand"]=0x4b7b2
        with self.assertRaisesRegex(bind.PlayerFindProofError,"branch_changed"):
            bind.multiplayer_branch(changed)
        src=aot.emit_c(methods,[bind.ROOT],player_find_proof=proof,**options)
        self.assertIn("cup_rt_player_multiplayer_read(&mode)!=1",src)
        with self.assertRaisesRegex(aot.Unsupported,"opcode not implemented"):
            aot.emit_c(methods,[bind.ROOT],player_find_proof={k:v for k,v in proof.items() if k!="multiplayer_read"},
                       **options)
        code[0]["operand"]={**MP,"rid":0x48c3}
        with self.assertRaisesRegex(aot.Unsupported,"read or branch changed"):
            aot.emit_c(methods,[bind.ROOT],player_find_proof=proof,**options)

    @unittest.skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT"),"set CUPHEAD_PRIVATE_AUDIT")
    def test_private_original_branch(self):
        folder=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])
        canonical=folder/"CUPHEAD-MANAGED-METHODS.jsonl"
        methods=aot.read_methods(canonical if canonical.is_file() else folder/"methods.jsonl",bind.GAME)
        self.assertGreater(bind.multiplayer_branch(methods[bind.ROOT]["instructions"]),0)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_live_bound_false_and_true_select_different_original_branches_on_arm11(self):
        methods,options,proof=fixture()
        src=aot.emit_c(methods,[bind.ROOT],player_find_proof=proof,**options)
        cc=shlex.split(os.environ["ARM11_CC"])
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); obj=p/"player.o"; ld=p/"entry.ld"; elf=p/"check.elf"; c=p/"main.c"
            aot.compile_object(src,obj,cc)
            c.write_text("""
#include "cuphead_object_arena.h"
#include "cuphead_player_mode.h"
static _Alignas(8) unsigned char arena[256];
extern void cup_aot_060012c4(unsigned char *);
int main(void) {
    uint32_t out = 7;
    if (cup_rt_player_multiplayer_read(&out) || out != 7 || cup_rt_player_multiplayer_write(0,0)) return 1;
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 2;
    const uint32_t g = cup_rt_generation();
    if (cup_rt_player_multiplayer_read(&out) || cup_rt_player_multiplayer_write(g,2)) return 3;
    unsigned char *level = cup_rt_new(0x02000491u,8);
    if (!level || !cup_rt_player_multiplayer_write(g,0)) return 4;
    level[4] = 1; level[0] = 9;
    cup_aot_060012c4(level);
    if (level[0]) return 5;
    if (!cup_rt_player_multiplayer_write(g,1)) return 6;
    cup_aot_060012c4(level);
    if (level[0] != 1) return 7;
    level[4] = 0;
    cup_aot_060012c4(level);
    if (level[0] || cup_rt_player_multiplayer_read(0)) return 8;
    if (!cup_rt_bind_arena(arena,sizeof arena) || cup_rt_player_multiplayer_read(&out) ||
        out != 7 || cup_rt_player_multiplayer_write(g,0)) return 9;
    return 0;
}
""",encoding="ascii")
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                            "-nostdlib","-O2",f"-I{native}",f"-Wl,-e,main,-T,{ld}",str(c),str(obj),
                            str(native/"cuphead_object_arena.c"),str(native/"cuphead_player_mode.c"),
                            "-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)
