import os
import unittest
import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path

from .cuphead_opening_blur_render import emit
from .cuphead_player_template_native import run_private_arm11

def run(binding, compiler):
    fixture=Path(__file__).with_name("native")/"tests"/"opening_blur_render_fixture.c"
    run_private_arm11(binding.decode("ascii")+"\n"+fixture.read_text(),compiler,
                      extra_sources=("cuphead_opening_blur_render.c","cuphead_managed_string.c"))

def run_state(binding):
    native=Path(__file__).with_name("native").resolve()
    with TemporaryDirectory(prefix="cuphead-blur-state-") as tmp:
        tmp=Path(tmp)
        (tmp/"state-binding.c").write_bytes(binding)
        exe=tmp/("test.exe" if os.name=="nt" else "test")
        sanitizer=[] if os.name=="nt" else ["-fsanitize=undefined","-fno-sanitize-recover=undefined"]
        subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror",*sanitizer,"-I",native,tmp/"state-binding.c",
                        native/"tests/opening_blur_state_fixture.c",native/"cuphead_opening_blur_state.c",
                        native/"cuphead_object_arena.c","-lm","-o",exe],check=True)
        subprocess.run([exe],check=True)

class BlurRenderTest(unittest.TestCase):
    def test_settings_state(self):
        run_state(emit("SyntheticProperty",12,44,64))

    @unittest.skipUnless(os.getenv("CUP_BLUR_ORIGINAL_BINDING"), "original private binding not staged")
    def test_original_settings_state(self):
        run_state(Path(os.environ["CUP_BLUR_ORIGINAL_BINDING"]).read_bytes())

    def test_reject_unbounded_or_unsafe_binding(self):
        for args in (("not-valid",4),("x",53),("x",3),("x",True),("ñ",4),("x"*65,4)):
            with self.subTest(args=args),self.assertRaises(ValueError):
                emit(*args)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"ARM11_CC is not set")
    def test_scoped_command_sequence(self):
        run(emit("SyntheticProperty",12),os.environ["ARM11_CC"])

    @unittest.skipUnless(os.getenv("CUP_BLUR_ORIGINAL_BINDING") and os.getenv("ARM11_CC"),
                         "original private binding not staged")
    def test_original_scoped_command_sequence(self):
        run(Path(os.environ["CUP_BLUR_ORIGINAL_BINDING"]).read_bytes(),os.environ["ARM11_CC"])
