import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11

NATIVE=Path(__file__).with_name("native")
UNITS=("cuphead_original_boot_session", "cuphead_title_scene_request","cuphead_scene_destination_async",
       "cuphead_scene_destination_world","cuphead_scene_handoff","cuphead_scene_membership","cuphead_boot_statics",
       "cuphead_managed_string","cuphead_unity_create","cuphead_first_awake","cuphead_boot_start_flow",
       "cuphead_first_start","cuphead_start_wait_clock","cuphead_start_title_coroutine","cuphead_start_fx_animation_task","cuphead_start_fx_cache")
FIXTURE=NATIVE/"cuphead_original_boot_session_test.c"


class OriginalBootSessionTests(unittest.TestCase):
    def test_opening_request_publication_activation_and_draw_ownership(self):
        cc=shutil.which("cc")
        if os.name=="nt" or not cc:
            self.skipTest("requires host C compiler")
        with tempfile.TemporaryDirectory() as d:
            exe=Path(d)/"boot-session"
            subprocess.run([cc,"-Werror","-Wall","-Wextra","-O2","-std=c11","-no-pie",
                            "-fsanitize=undefined",str(FIXTURE),
                            *(str(NATIVE/(n+".c")) for n in (*UNITS,"cuphead_unity_objects","cuphead_object_arena")),
                            "-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11 compiler")
    def test_same_contract_on_arm11(self):
        run_private_arm11(FIXTURE.read_text(encoding="ascii"),os.environ["ARM11_CC"],
                          extra_sources=tuple(n+".c" for n in UNITS))
