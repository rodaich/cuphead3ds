"""Generic animation clock regression (no game data)."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

NATIVE=Path(__file__).resolve().parent/"native"

class FrameTimelineTests(unittest.TestCase):
    def test_variable_steps_boundaries_loop_and_end(self):
        cc=shutil.which("cc") or shutil.which("clang")
        if not cc:
            self.skipTest("host C compiler unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            binary=Path(tmp)/"timeline"
            subprocess.run([cc,"-std=c11","-O2","-Wall","-Wextra","-Werror",
                str(NATIVE/"ctr_frame_timeline.c"),str(NATIVE/"ctr_frame_timeline_test.c"),
                "-o",str(binary)],check=True)
            subprocess.run([str(binary)],check=True)
