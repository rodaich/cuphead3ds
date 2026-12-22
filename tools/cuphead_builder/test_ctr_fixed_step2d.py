"""Host-side generic fixed clock and discrete bounds test."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

NATIVE=Path(__file__).resolve().parent/"native"

class FixedStepTests(unittest.TestCase):
    def test_variable_delta_and_bounds(self):
        cc=shutil.which("cc") or shutil.which("clang")
        if not cc:
            self.skipTest("host C compiler unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            binary=Path(tmp)/"motion"
            subprocess.run([cc,"-std=c11","-O2","-Wall","-Wextra","-Werror",
                str(NATIVE/"ctr_fixed_step2d.c"),str(NATIVE/"ctr_fixed_step2d_test.c"),
                "-o",str(binary)],check=True)
            subprocess.run([str(binary)],check=True)
