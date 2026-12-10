"""Native fixture for recorded BoxCast data transport (does not simulate Unity)."""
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
INPUTS = [str(NATIVE / name) for name in (
    "cuphead_boxcast_replay_test.c", "cuphead_boxcast_replay.c", "cuphead_object_arena.c")]


class BoxCastReplayTests(unittest.TestCase):
    def test_checked_exact_layout_host(self):
        if not sys.platform.startswith("linux") or not shutil.which("cc"):
            self.skipTest("Linux C compiler required for the low 32-bit arena fixture")
        with tempfile.TemporaryDirectory() as folder:
            executable = Path(folder) / "proof"
            subprocess.run(["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                            "-no-pie", "-fsanitize=undefined", "-fno-sanitize-recover=all",
                            *INPUTS, "-o", str(executable)], check=True)
            self.assertEqual(subprocess.run([str(executable)], timeout=10).returncode, 0)

    def test_checked_exact_layout_arm11(self):
        cc = os.getenv("ARM11_CC")
        if not cc:
            self.skipTest("set ARM11_CC")
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            script = root / "proof.ld"
            script.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            executable = root / "proof.elf"
            subprocess.run([*shlex.split(cc), "-march=armv6k", "-marm", "-mfloat-abi=hard",
                            "-mfpu=vfp", "-ffreestanding", "-nostdlib", "-O2",
                            "-Wall", "-Wextra", "-Werror", f"-Wl,-e,main,-T,{script}",
                            *INPUTS, "-o", str(executable)], check=True)
            arm.FixedTimeTests.run_elf(self, executable)
