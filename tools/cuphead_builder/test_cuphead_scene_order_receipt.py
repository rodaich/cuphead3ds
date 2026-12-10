"""Native loader can use only a matching original observation for query order."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11

NATIVE=Path(__file__).with_name("native")


class SceneOrderReceiptTests(unittest.TestCase):
    @unittest.skipUnless(os.name!="nt" and shutil.which("cc"),"requires a Unix C compiler")
    def test_host_rejects_stale_and_conflicting_order_evidence(self):
        names=("cuphead_scene_order_receipt_test.c","cuphead_scene_order_receipt.c",
               "cuphead_unity_objects.c","cuphead_object_arena.c")
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"check"
            subprocess.run(["cc","-std=c11","-O2","-Wall","-Wextra","-Werror","-fsanitize=undefined",
                            "-fno-sanitize-recover=undefined",*(str(NATIVE/n) for n in names),
                            "-o",str(out)],check=True)
            subprocess.run([str(out)],check=True)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11 compiler")
    def test_arm11_preserves_grounded_observed_order_only(self):
        source=(NATIVE/"cuphead_scene_order_receipt_test.c").read_text(encoding="ascii")
        run_private_arm11(source,os.environ["ARM11_CC"],extra_sources=("cuphead_scene_order_receipt.c",))
