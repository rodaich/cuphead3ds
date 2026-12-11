import copy
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

from tools.cuphead_builder import cuphead_arm11_aot as aot, cuphead_triggers_static_proof as p
from tools.cuphead_builder import test_cuphead_fixed_time as arm
from tools.cuphead_builder.cuphead_collision_layout import Metadata
from tools.cuphead_builder.test_cuphead_player_camera_levelinit import audit


class TriggersStaticTests(unittest.TestCase):
    @unittest.skipUnless(audit(),"requires authorized original audit")
    def test_original_all_static_reads_and_writes(self):
        methods=aot.read_methods(audit(),p.GAME)
        p.verify_archive(methods)
        bad=copy.deepcopy(methods[p.CCTOR])
        bad["instructions"][3]["operand"]["rid"]-=1
        with self.assertRaisesRegex(ValueError,"triggers_field_identity"):
            p.verify_scoped_method(p.CCTOR,bad)

    @unittest.skipUnless(audit() and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),"requires authorized original DLL")
    def test_linked_original_triggers_slots_initializer_and_class_init_policy(self):
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            bound=p.prove_triggers_statics(md,aot.read_methods(audit(),p.GAME))
        finally:
            md.close()
        self.assertEqual(bound,p.receipt(bound["before_field_init"]))

    @unittest.skipUnless(os.getenv("ARM11_CC") and audit(),"requires ARM11_CC and original audit")
    def test_original_cctor_runs_once_per_generation_on_arm11(self):
        original=aot.read_methods(audit(),p.GAME)
        methods={t:original[t] for t in p.DIGESTS}
        methods[0x060012c4]={}
        refs={"0x020009bb":"Triggers","0x020009d2":"AbstractPlayerController"}
        # This isolated test explicitly invokes the class-init driver.
        proof=dict(original_find_player_controllers_verified=True,controller_type=0x020009d2,
                   call_offset=1,triggers_statics=p.receipt(False))
        code=aot.emit_c(methods,[p.CCTOR],ref_types=refs,player_find_proof=proof,unity_registry=True)
        self.assertIn("cup_u_triggers_finish()",code)
        cc=shlex.split(os.environ["ARM11_CC"])
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            directory=Path(tmp)
            obj,ld,elf=(directory/n for n in ("init.o","link.ld","test.elf"))
            aot.compile_object(code,obj,cc)
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                "-nostdlib","-std=c11","-O2","-Wall","-Wextra","-Werror",f"-Wl,-e,main,-T,{ld}",
                *[str(native/name) for name in ("cuphead_triggers_static_test.c","cuphead_triggers_static.c",
                                                "cuphead_object_arena.c")],str(obj),"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf,instruction_budget=100000)
