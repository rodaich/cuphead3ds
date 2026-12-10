"""Exercise the two original PlayerDeathEffect reference slots in native and ARM11 fixtures."""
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

NATIVE = Path(__file__).with_name("native")
SOURCES = [str(NATIVE / (name + ".c")) for name in (
    "cuphead_player_revive_field_test", "cuphead_player_revive_field", "cuphead_player_revive_delegate",
    "cuphead_unity_objects", "cuphead_object_arena", "cuphead_delegate",
)]


class PlayerReviveFieldTests(unittest.TestCase):
    def test_host_ubsan(self):
        cc = shutil.which("cc")
        if not cc or os.name == "nt":
            self.skipTest("requires a Unix C compiler with UBSan")
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "death"
            subprocess.run([cc,"-std=c11","-O2","-Wall","-Wextra","-Werror",
                            "-no-pie","-fsanitize=undefined","-fno-sanitize-recover=all",
                            *SOURCES,"-o",str(binary)],check=True)
            subprocess.run([str(binary)],check=True)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11_CC")
    def test_arm11(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ld=root/"entry.ld"
            binary=root/"death.elf"
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*shlex.split(os.environ["ARM11_CC"]),"-march=armv6k","-marm",
                            "-mfloat-abi=hard","-mfpu=vfp","-ffreestanding","-nostdlib",
                            "-std=c11","-O2","-Wall","-Wextra","-Werror",
                            f"-Wl,-e,main,-T,{ld}",*SOURCES,"-o",str(binary)],check=True)
            # Allow the bounded arena-exhaustion and registry walks with GCC as well as Clang.
            arm.FixedTimeTests.run_elf(self,binary,instruction_budget=300000)
