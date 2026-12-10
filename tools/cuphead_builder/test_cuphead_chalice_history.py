"""Check the original Chalice history has one two-entry backing array."""
import copy
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

from tools.cuphead_builder import cuphead_arm11_aot as aot, cuphead_chalice_history_proof as p
from tools.cuphead_builder import test_cuphead_fixed_time as arm
from tools.cuphead_builder.cuphead_collision_layout import Metadata
from tools.cuphead_builder.test_cuphead_player_camera_levelinit import audit


class ChaliceHistoryTests(unittest.TestCase):
    @unittest.skipUnless(audit(),"requires authorized original CIL audit")
    def test_archive_pins_publication_reads_and_operand_identity(self):
        methods=aot.read_methods(audit(),p.GAME)
        for token in (p.CCTOR,p.RESET,p.UNEQUIP,p.STATS):
            self.assertTrue(p.verify_scoped_caller(token,methods[token]))
        bogus=copy.deepcopy(methods[p.UNEQUIP])
        bogus["instructions"][0]["operand"]["rid"]+=1
        with self.assertRaisesRegex(p.ChaliceHistoryError,"stats_chalice_access_changed"):
            p.verify_scoped_caller(p.UNEQUIP,bogus)
        bogus=copy.deepcopy(methods[p.CCTOR])
        bogus["instructions"][-2]["offset"]+=1
        with self.assertRaisesRegex(p.ChaliceHistoryError,"stats_chalice_access_changed"):
            p.verify_scoped_caller(p.CCTOR,bogus)

    @unittest.skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and audit(),
                         "requires authorized linked original DLL")
    def test_linked_original_cctor_array_and_all_direct_uses(self):
        methods=aot.read_methods(audit(),p.GAME)
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            proven=p.prove_chalice_history(md,methods)
        finally:
            md.close()
        self.assertEqual(proven,p.receipt())
        self.assertFalse(proven["covers_class_initialization"])

    @unittest.skipUnless(audit() and os.getenv("ARM11_CC"),"requires original audit and ARM11_CC")
    def test_original_unequip_clears_only_selected_array_entry_in_arm11(self):
        original=aot.read_methods(audit(),p.GAME)
        methods={k:original[k] for k in (p.CCTOR,p.RESET,p.UNEQUIP,p.STATS)}
        methods[0x060012c4]={}
        options=dict(enum32={"0x02000ac8":"08"},unity_registry=True,
                     ref_types={"0x020009d2":"AbstractPlayerController","0x02000acb":"PlayerManager"},
                     player_find_proof=dict(original_find_player_controllers_verified=True,
                         controller_type=0x020009d2,call_offset=1,stats_chalice_history=p.receipt()))
        code=aot.emit_c(methods,[p.UNEQUIP],**options)
        self.assertIn("cup_u_read_player_was_chalice(&",code)
        self.assertIn("cup_rt_store_cli_byte_element(",code)
        native=Path(__file__).with_name("native")
        cc=shlex.split(os.environ["ARM11_CC"])
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            obj,main,ld,elf=(root/n for n in ("history.o","test.c","test.ld","test.elf"))
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            main.write_text(r"""
#include "cuphead_cli_byte_array.h"
#include "cuphead_object_arena.h"
#include "cuphead_player_manager_players.h"
/* The controlled fixture supplies the CLR .cctor's final newarr/stsfld.
 * It is not a replacement for the other original .cctor operations. */
extern void cup_aot_0600425b(uint32_t player);
static _Alignas(8) unsigned char arena[4096], second[4096];
#define TAG 0x02c00002u
int main(void) {
    unsigned char *slot=0;
    if (!cup_rt_bind_arena(arena,sizeof arena) || cup_u_read_player_was_chalice(&slot)) return 1;
    unsigned char *history=cup_rt_new_cli_byte_array(TAG,2);
    unsigned char *wrong=cup_rt_new_cli_byte_array(TAG,1);
    if (!history || !wrong || cup_u_publish_player_was_chalice(wrong) ||
        !cup_u_publish_player_was_chalice(history) || cup_u_publish_player_was_chalice(history)) return 2;
    if (!cup_rt_store_cli_byte_element(history,TAG,0,1) || !cup_rt_store_cli_byte_element(history,TAG,1,1))
        return 3;
    cup_aot_0600425b(0);
    uint32_t first=2,other=2;
    if (!cup_u_read_player_was_chalice(&slot) || slot!=history ||
        !cup_rt_load_cli_byte_element(slot,TAG,0,&first) || first ||
        !cup_rt_load_cli_byte_element(slot,TAG,1,&other) || other!=1) return 4;
    cup_aot_0600425b(1);
    if (!cup_rt_load_cli_byte_element(slot,TAG,1,&other) || other) return 5;
    if (!cup_rt_bind_arena(second,sizeof second) || cup_u_read_player_was_chalice(&slot) || slot!=history)
        return 6;
    return 0;
}
""",encoding="ascii")
            aot.compile_object(code,obj,cc)
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                            "-nostdlib","-std=c11","-O2","-Wall","-Wextra","-Werror",
                            "-ffunction-sections","-fdata-sections",f"-Wl,-e,main,--gc-sections,-T,{ld}",
                            "-I",str(native),str(main),str(obj),
                            *(str(native/(k+".c")) for k in ("cuphead_player_manager_players",
                                "cuphead_cli_byte_array","cuphead_object_arena")),
                            "-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf,instruction_budget=300000)
