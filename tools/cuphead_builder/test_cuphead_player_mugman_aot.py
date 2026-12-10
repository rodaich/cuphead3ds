"""Exercise the original branch, with test-only fixture callee bodies."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from . import cuphead_arm11_aot as aot
    from . import test_cuphead_fixed_time as arm
except ImportError:
    import cuphead_arm11_aot as aot
    import test_cuphead_fixed_time as arm


def instruction(offset, opcode, raw, operand=None):
    return dict(offset=offset, opcode=opcode, bytes=raw, operand=operand)


class PlayerMugmanAotTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("ARM11_CC") and
        (os.getenv("CUPHEAD_LOCAL_ARCHIVE") or os.getenv("CUPHEAD_PRIVATE_AUDIT")),
        "requires ARM11 toolchain and authorized original audit")
    def test_original_character_selection_branches(self):
        local=os.getenv("CUPHEAD_LOCAL_ARCHIVE")
        log=Path(local)/"methods.jsonl" if local else Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        original=aot.read_methods(log,"Assembly-CSharp.dll")
        root=0x06003d0a
        getter=0x06003cdd
        get_id=0x06003b14
        set_sprites=0x06003d0b
        methods={k:dict(original[k]) for k in (root,getter,get_id,set_sprites)}
        methods[0x060012c4]={}  # Receipt anchor, not part of this test's closure.
        # Give the original branch a real player pointer through a deliberately
        # minimal fixture getter. This test does not enroll the production
        # animation controller object layout or execute original SetSprites.
        owner="0x02000a11"
        player_base="0x020009d2"
        player="0x02000a1d"
        base=methods[getter]["declaring_type_token"]
        def fake_field(rid, tag, symbol):
            return dict(kind="metadata_token",table="Field",rid=rid,declaring_type_token=tag,symbol=symbol)
        actor_field=fake_field(0xfff0,base,"AbstractLevelPlayerComponent::fixture")
        observed_field=fake_field(0xfff1,owner,"LevelPlayerAnimationController::fixture")
        methods[getter].update(instructions=[
            instruction(0,"ldarg.0","02"),instruction(1,"ldfld","7bf0ff0004",actor_field),instruction(6,"ret","2a")])
        methods[set_sprites].update(instructions=[
            instruction(0,"ldarg.0","02"),instruction(1,"ldarg.1","03"),
            instruction(2,"stfld","7df1ff0004",observed_field),instruction(7,"ret","2a")])
        real_id=methods[get_id]["instructions"][1]["operand"]
        fields={
            "0x0400fff0":{"offset":0,"object_size":8,"owner":"AbstractLevelPlayerComponent","signature_hex":"0612a874","owner_token":base,"symbol":actor_field["symbol"]},
            "0x0400fff1":{"offset":4,"object_size":8,"owner":"LevelPlayerAnimationController","signature_hex":"0602","owner_token":owner,"symbol":observed_field["symbol"]},
            f"0x04{real_id['rid']:06x}":{"offset":0,"object_size":4,"owner":"AbstractPlayerController","signature_hex":"0611ab20","owner_token":player_base,"symbol":real_id["symbol"]},
        }
        receipt=dict(original_find_player_controllers_verified=True,controller_type=0x020009d2,call_offset=1,
            player_mugman_flag=dict(field=0x040048ca,owner=0x02000acb,field_signature="0602",
                cctor=0x06004280,default_zero=True,levelinit_reads={root:(0x21b088,0x21b0a2),
                0x060040b8:(0x2313ff,0x231445)},sole_writer=(0x06003a10,0x20e6e1),
                writer_value_getter=0x06003a1a,writer_value_field=0x04004258,
                writer_read=(0x06003a10,0x20e6f1),covers_cross_assembly_writes=False))
        options=dict(enum32={"0x02000ac8":"08"},ref_types={owner:"LevelPlayerAnimationController",
            base:"AbstractLevelPlayerComponent",player:"LevelPlayerController",player_base:"AbstractPlayerController"},
            base_prefixes={owner:base,player:player_base},fields=fields,
            player_find_proof=receipt,unity_registry=True,arena_ref_writes=True)
        source=aot.emit_c(methods,[root],**options)
        self.assertGreaterEqual(source.count("if (!cup_u_read_player1_is_mugman("),2)
        original_body=methods[root]["instructions"]
        methods[root]["instructions"]=[dict(row,bytes="7ecb480004") if row["offset"]==0x21b0a2 else row
                                       for row in original_body]
        with self.assertRaisesRegex(aot.Unsupported,"field site changed"):
            aot.emit_c(methods,[root],**options)
        methods[root]["instructions"]=original_body
        cc=shlex.split(os.environ["ARM11_CC"])
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); obj=p/"choice.o"; ld=p/"entry.ld"; elf=p/"check.elf"; main=p/"main.c"
            aot.compile_object(source,obj,cc)
            main.write_text("""
#include "cuphead_object_arena.h"
#include "cuphead_player_manager_players.h"
static _Alignas(8) unsigned char arena[256];
extern void cup_aot_06003d0a(unsigned char *);
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *anim=cup_rt_new(0x02000a11,8), *actor=cup_rt_new(0x02000a1d,4);
    if (!anim || !actor || !cup_rt_store_ref(anim,actor,0x02000a1d)) return 2;
    for (unsigned flag=0;flag<2;++flag) {
        if (!cup_u_write_player1_is_mugman(flag)) return 3;
        for (unsigned id=0;id<2;++id) {
            actor[0]=id; anim[4]=2;
            cup_aot_06003d0a(anim);
            if (anim[4]!=(id==flag)) return 4;
        }
    }
    return 0;
}
""",encoding="ascii")
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                            "-nostdlib","-O2",f"-I{native}",f"-Wl,-e,main,-T,{ld}",str(main),str(obj),
                            *[str(native/name) for name in ("cuphead_player_manager_players.c",
                                                           "cuphead_object_arena.c","cuphead_unity_objects.c")],
                            "-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)
