import os
from pathlib import Path
import shlex
import subprocess
from tempfile import TemporaryDirectory
import unittest

from .cuphead_player_template_native import run_private_arm11


class BlurSubmitTest(unittest.TestCase):
    @unittest.skipUnless(os.getenv("CUP_BLUR_DRAW_PRIVATE"),"private original shader inputs required")
    def test_original_submission(self):
        private=Path(os.environ["CUP_BLUR_DRAW_PRIVATE"]).resolve()
        native=Path(__file__).with_name("native").resolve()
        fixture=native/"tests"/"opening_blur_submit_fixture.c"
        links=[private/n for n in ("blur-vertex.c","blur-fragment.c","blur-draw.c")]
        links += [native/n for n in ("cuphead_opening_blur_submit.c","cuphead_opening_quad_vertices.c",
                                    "cuphead_opening_raster.c","cuphead_opening_sampler.c")]
        flags=["-std=c11","-O2","-Wall","-Wextra","-Werror","-ffp-contract=off","-fno-fast-math",
               "-ffunction-sections","-fdata-sections","-Wl,--gc-sections"]
        with TemporaryDirectory(prefix="cuphead-opening-owned-blur-") as folder:
            exe=Path(folder)/"test"
            subprocess.run(["cc",*flags,"-no-pie","-fsanitize=undefined","-fno-sanitize-recover=undefined",
                            "-I",native,fixture,*links,private/"blur-render.c",native/"cuphead_opening_blur_render.c",
                            native/"cuphead_managed_string.c",native/"cuphead_object_arena.c",
                            native/"cuphead_opening_blur_pool.c",native/"cuphead_unity_objects.c","-lm","-o",exe],
                           check=True,capture_output=True)
            result=subprocess.run([exe],capture_output=True,check=False)
            self.assertEqual(result.returncode,0,"controlled BlurGamma fixture stage")
        if os.getenv("ARM11_CC"):
            run_private_arm11("#define ARM_PASS_ZERO 1\n"+fixture.read_text(),
                [*shlex.split(os.environ["ARM11_CC"]),*flags,"-DARM_PASS_ZERO=1"],
                extra_sources=links)
