import copy
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

from tools.cuphead_builder import cuphead_arm11_aot as aot, cuphead_dice_palace_static_proof as p
from tools.cuphead_builder import test_cuphead_fixed_time as arm
from tools.cuphead_builder.cuphead_collision_layout import Metadata
from tools.cuphead_builder.test_cuphead_player_camera_levelinit import audit


class DicePalaceStaticTests(unittest.TestCase):
    @unittest.skipUnless(audit(),"requires authorized original audit")
    def test_original_static_reads_and_all_writers_are_scoped(self):
        methods=aot.read_methods(audit(),p.GAME)
        p.verify_archive(methods)
        bad=dict(methods)
        bad[p.STATS]=copy.deepcopy(methods[p.STATS])
        next(i for i in bad[p.STATS]["instructions"] if i["offset"]==0x23c93b)["operand"]["rid"]+=1
        with self.assertRaisesRegex(ValueError,"dice_palace_direct_uses_changed"):
            p.verify_archive(bad)

    @unittest.skipUnless(audit() and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                         "requires authorized original DLL")
    def test_original_dll_has_exact_static_fields_and_cctor(self):
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            receipt=p.prove_dice_palace_statics(md,aot.read_methods(audit(),p.GAME))
        finally:
            md.close()
        self.assertEqual((receipt["first_entry"],receipt["chalice_player"]),(p.FIRST,p.PLAYER))
        self.assertFalse(receipt["covers_runtime_initialization"])

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11_CC")
    def test_native_slots_preserve_cctor_barrier_and_original_writers_on_arm11(self):
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            elf,ld=(Path(tmp)/name for name in ("dice.elf","entry.ld"))
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            cc=shlex.split(os.environ["ARM11_CC"])
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                "-nostdlib","-std=c11","-O2","-Wall","-Wextra","-Werror",f"-Wl,-e,main,-T,{ld}",
                *[str(native/name) for name in ("cuphead_dice_palace_static_test.c","cuphead_dice_palace_static.c",
                                                "cuphead_object_arena.c")],"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf,instruction_budget=100000)
