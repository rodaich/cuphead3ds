import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

from tools.cuphead_builder import cuphead_arm11_aot as aot, cuphead_boot_statics_proof as p
from tools.cuphead_builder import test_cuphead_fixed_time as arm
from tools.cuphead_builder.cuphead_collision_layout import Metadata
from tools.cuphead_builder.test_cuphead_player_camera_levelinit import audit


class CupheadBootStaticsTests(unittest.TestCase):
    @unittest.skipUnless(audit() and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),"requires original DLL")
    def test_linked_original_cuphead_static_slots_and_empty_cctor(self):
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            bound=p.prove_boot_statics(md,aot.read_methods(audit(),p.GAME))
        finally:
            md.close()
        self.assertEqual(bound,p.receipt())

    @unittest.skipUnless(audit() and os.getenv("ARM11_CC"),"requires original audit and ARM11 compiler")
    def test_original_current_accessors_preserve_managed_tombstone_on_arm11(self):
        original=aot.read_methods(audit(),p.GAME)
        methods={t:original[t] for t in p.SOURCES}
        methods[0x060012c4]={}
        for token in p.SOURCES:
            p.scoped_sites(token,methods[token])
        options=dict(ref_types={"0x020003ed":"Cuphead","0x020009d2":"AbstractPlayerController"},
                     unity_registry=True,player_find_proof=dict(original_find_player_controllers_verified=True,
                       controller_type=0x020009d2,call_offset=1,boot_statics=p.receipt()))
        code=aot.emit_c(methods,[p.GET,p.SET],**options)
        native=Path(__file__).with_name("native")
        cc=shlex.split(os.environ["ARM11_CC"])
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            obj,ld,elf=(folder/x for x in ("original.o","entry.ld","test.elf"))
            aot.compile_object(code,obj,cc)
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                            "-nostdlib","-std=c11","-O2","-Wall","-Wextra","-Werror",f"-Wl,-e,main,-T,{ld}",
                *[str(native/x) for x in ("cuphead_boot_statics_test.c","cuphead_boot_statics.c",
                                         "cuphead_unity_objects.c","cuphead_object_arena.c")],str(obj),"-o",str(elf)],
                check=True)
            arm.FixedTimeTests.run_elf(self,elf,instruction_budget=250000)
