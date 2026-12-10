"""Test exact parameterless Action slots in native and ARM11 arenas."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest

from tools.cuphead_builder.test_cuphead_fixed_time import FixedTimeTests as arm

NATIVE = Path(__file__).with_name("native")
SOURCES = [str(NATIVE / (name + ".c")) for name in (
    "cuphead_level_stats_event_test","cuphead_level_stats_event","cuphead_damage_event",
    "cuphead_delegate_slot","cuphead_delegate","cuphead_object_arena",
)]


class LevelStatsEventTests(unittest.TestCase):
    def test_host_ubsan(self):
        cc=shutil.which("cc")
        if not cc or os.name=="nt":
            self.skipTest("requires Unix UBSan")
        with tempfile.TemporaryDirectory() as tmp:
            binary=Path(tmp)/"level-stats"
            subprocess.run([cc,"-std=c11","-O2","-Wall","-Wextra","-Werror","-no-pie",
                            "-fsanitize=undefined","-fno-sanitize-recover=all",
                            *SOURCES,"-o",str(binary)],check=True)
            subprocess.run([str(binary)],check=True)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11_CC")
    def test_arm11_event_slots(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); ld=root/"entry.ld"; elf=root/"events.elf"
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*shlex.split(os.environ["ARM11_CC"]),"-march=armv6k","-marm",
                            "-mfloat-abi=hard","-mfpu=vfp","-ffreestanding","-nostdlib",
                            "-std=c11","-O2","-Wall","-Wextra","-Werror",
                            f"-Wl,-e,main,-T,{ld}",*SOURCES,"-o",str(elf)],check=True)
            # Full checked arena scans and multicast validation vary by ARM compiler.
            arm.run_elf(self,elf,instruction_budget=300000)
