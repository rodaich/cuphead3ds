"""Exercise scoped revive position on its registered root and real pose service order."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest

try:
    from . import test_cuphead_fixed_time as arm
except ImportError:
    import test_cuphead_fixed_time as arm

NATIVE=Path(__file__).with_name("native")
SOURCES=[str(NATIVE/(n+".c")) for n in ("cuphead_revive_position_test","cuphead_revive_position",
                                      "cuphead_object_arena","cuphead_unity_objects","cuphead_spawn_position")]


class RevivePositionTests(unittest.TestCase):
    def test_host_ubsan(self):
        cc=shutil.which("cc")
        if not cc or os.name=="nt":
            self.skipTest("requires Unix CC")
        with tempfile.TemporaryDirectory() as tmp:
            exe=Path(tmp)/"activation"
            subprocess.run([cc,"-std=c11","-O2","-Wall","-Wextra","-Werror","-no-pie",
                            "-fsanitize=undefined","-fno-sanitize-recover=all",*SOURCES,"-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11_CC")
    def test_arm11(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ld,exe=root/"entry.ld",root/"activation.elf"
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            subprocess.run([*shlex.split(os.environ["ARM11_CC"]),"-march=armv6k","-marm",
                            "-mfloat-abi=hard","-mfpu=vfp","-ffreestanding","-nostdlib","-std=c11",
                            "-O2","-Wall","-Wextra","-Werror",f"-Wl,-e,main,-T,{ld}",*SOURCES,
                            "-o",str(exe)],check=True)
            arm.FixedTimeTests.run_elf(self,exe)
