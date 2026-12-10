"""Exact side-key storage subset for the Bounds collider dictionary."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

try:
    from . import test_cuphead_fixed_time as arm
except ImportError:
    import test_cuphead_fixed_time as arm

NATIVE = Path(__file__).resolve().with_name("native")
SOURCES = tuple(str(NATIVE / n) for n in ("cuphead_bounds_slots_test.c", "cuphead_bounds_slots.c",
                                         "cuphead_object_arena.c", "cuphead_unity_objects.c"))


class BoundsSlotsTests(unittest.TestCase):
    def test_preserves_presence_and_fake_null_host(self):
        if not sys.platform.startswith("linux") or not shutil.which("cc"):
            self.skipTest("Linux C compiler required for 32bit arena fixture")
        with tempfile.TemporaryDirectory() as temp:
            exe = Path(temp)/"slots"
            subprocess.run(["cc","-std=c11","-O2","-Wall","-Wextra","-Werror","-no-pie",
                            "-fsanitize=undefined","-fno-sanitize-recover=all",*SOURCES,"-o",str(exe)],
                           check=True)
            self.assertEqual(subprocess.run([str(exe)], timeout=10).returncode, 0)

    def test_preserves_presence_and_fake_null_arm11(self):
        cc = os.getenv("ARM11_CC")
        if not cc:
            self.skipTest("set ARM11_CC")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            ld = root/"proof.ld"
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            elf = root/"proof.elf"
            subprocess.run([*shlex.split(cc),"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                            "-ffreestanding","-nostdlib","-O2","-Wall","-Wextra","-Werror",
                            f"-Wl,-e,main,-T,{ld}",*SOURCES,"-o",str(elf)], check=True)
            arm.FixedTimeTests.run_elf(self, elf)
