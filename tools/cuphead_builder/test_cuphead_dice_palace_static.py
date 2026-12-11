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
        self.assertIs(type(receipt["before_field_init"]),bool)
        self.assertEqual(receipt,p.receipt(receipt["before_field_init"]))

    @unittest.skipUnless(os.getenv("ARM11_CC") and audit(),"requires ARM11_CC and original audit")
    def test_complete_original_cctor_executes_and_publishes_all_three_slots_on_arm11(self):
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            elf,ld=(Path(tmp)/name for name in ("dice.elf","entry.ld"))
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            cc=shlex.split(os.environ["ARM11_CC"])
            original=aot.read_methods(audit(),p.GAME)
            methods={t:original[t] for t in (p.CCTOR,p.STATS)}
            methods[0x060012c4]={}
            proof=dict(original_find_player_controllers_verified=True,controller_type=0x020009d2,
                       call_offset=1,dice_palace_statics=p.receipt())
            options=dict(ref_types={"0x020005d4":"DicePalaceMainLevelGameInfo",
                                    "0x020009d2":"AbstractPlayerController"},
                         unity_registry=True,player_find_proof=proof)
            code=aot.emit_c(methods,[p.CCTOR],**options)
            self.assertIn("cup_u_dice_palace_static_finish(cup_rt_generation())",code)
            obj=Path(tmp)/"cctor.o"
            aot.compile_object(code,obj,cc)
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                "-nostdlib","-DCUP_DICE_PALACE_AOT_CCTOR","-std=c11","-O2","-Wall","-Wextra","-Werror",f"-Wl,-e,main,-T,{ld}",
                *[str(native/name) for name in ("cuphead_dice_palace_static_test.c","cuphead_dice_palace_static.c",
                                                "cuphead_object_arena.c")],str(obj),"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf,instruction_budget=100000)
