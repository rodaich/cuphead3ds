"""Portable C fixture for the native packed CLI byte-array ABI."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest


class CliByteArrayTests(unittest.TestCase):
    def test_native_packed_elements_and_live_bounds(self):
        configured = os.environ.get("CC")
        compiler = shlex.split(configured) if configured else [
            shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
        ]
        if not compiler or not compiler[0]:
            self.skipTest("native C compiler unavailable")
        native = Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / ("byte-array-test.exe" if os.name == "nt" else "byte-array-test")
            subprocess.run([*compiler, "-std=c11", "-Wall", "-Wextra", "-Werror",
                            str(native / "cuphead_cli_byte_array_test.c"),
                            str(native / "cuphead_cli_byte_array.c"),
                            str(native / "cuphead_object_arena.c"),
                            "-o", str(exe)], check=True)
            result = subprocess.run([str(exe)], check=False)
            self.assertEqual(result.returncode, 0, f"C fixture check failed at line {result.returncode}")
