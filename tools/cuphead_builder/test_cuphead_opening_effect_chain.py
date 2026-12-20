import os
from pathlib import Path
import shlex
import subprocess
from tempfile import TemporaryDirectory
import unittest

from .cuphead_player_template_native import run_private_arm11


class EffectChainTest(unittest.TestCase):
    def test_observed_order_and_private_terminal_target(self):
        native=Path(__file__).with_name("native").resolve()
        fixture=native/"tests"/"opening_effect_chain_fixture.c"
        files=("cuphead_opening_effect_chain.c","cuphead_scene_membership.c")
        with TemporaryDirectory(prefix="cuphead-effect-chain-") as work:
            exe=Path(work)/"test"
            result=subprocess.run(["cc","-std=c11","-O2","-Wall","-Wextra","-Werror",
                            "-fsanitize=undefined","-fno-sanitize-recover=undefined",
                            "-I",native,fixture,*(native/n for n in files),
                            native/"cuphead_object_arena.c",native/"cuphead_unity_objects.c","-o",exe],
                           check=True,capture_output=True)
            self.assertEqual(result.returncode,0)
            test=subprocess.run([exe],capture_output=True)
            self.assertEqual(test.returncode,0,"effect-chain fixture stage")
        if os.getenv("ARM11_CC"):
            run_private_arm11("#define CUP_CHAIN_ARM 1\n"+fixture.read_text(),
                shlex.split(os.environ["ARM11_CC"]),extra_sources=files)
