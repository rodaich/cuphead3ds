"""Exercise the registry-only root write in host and ARM11 fixtures."""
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
SOURCES = [str(NATIVE / filename) for filename in (
    "cuphead_spawn_position_test.c", "cuphead_spawn_position.c",
    "cuphead_object_arena.c", "cuphead_unity_objects.c",
)]


class SpawnPositionTests(unittest.TestCase):
    def test_host_verified_spawn_root(self):
        cc = shutil.which("gcc") or shutil.which("clang")
        if not cc or os.name == "nt":
            self.skipTest("requires a Unix native C compiler")
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "spawn"
            subprocess.run([cc, "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-O2", "-fsanitize=undefined", *SOURCES, "-o", str(exe)], check=True)
            subprocess.run([str(exe)], check=True)

    @unittest.skipUnless(os.getenv("ARM11_CC"), "set ARM11_CC")
    def test_arm11_verified_spawn_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            script, exe = path / "entry.ld", path / "spawn.elf"
            script.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n", encoding="ascii")
            subprocess.run([*shlex.split(os.environ["ARM11_CC"]), "-march=armv6k", "-marm",
                            "-mfloat-abi=hard", "-mfpu=vfp", "-ffreestanding", "-nostdlib",
                            "-O2", f"-Wl,-e,main,-T,{script}", *SOURCES, "-o", str(exe)], check=True)
            arm.FixedTimeTests.run_elf(self, exe)
