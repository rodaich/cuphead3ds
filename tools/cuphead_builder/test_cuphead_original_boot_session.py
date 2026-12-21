import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11

NATIVE=Path(__file__).with_name("native")
UNITS=("../platform/cuphead_original_device_boot","../platform/cuphead_original_title_loader","cuphead_original_boot_session", "cuphead_title_scene_request","cuphead_scene_destination_async",
       "cuphead_3ds_rewired_digital","cuphead_rewired_buttons",
       "cuphead_scene_destination_world","cuphead_scene_handoff","cuphead_scene_membership","cuphead_boot_statics",
       "cuphead_managed_string","cuphead_title_preload_names","cuphead_unity_create","cuphead_first_awake","cuphead_boot_start_flow",
       "cuphead_first_start","cuphead_start_wait_clock","cuphead_start_title_coroutine","cuphead_start_fx_animation_task","cuphead_start_fx_cache","cuphead_opening_scene_frame",
       "cuphead_title_sprite_bindings","cuphead_unity_sprite_links","cuphead_unity_sprite_state","cuphead_unity_scene_view_state",
       "cuphead_stage_sprite_pages","cuphead_pica_sprite_draw","cuphead_pica_page_residency","cuphead_pica_tex_upload")
FIXTURE=NATIVE/"cuphead_original_boot_session_test.c"


class OriginalBootSessionTests(unittest.TestCase):
    def test_opening_request_publication_activation_and_draw_ownership(self):
        cc=shutil.which("cc")
        if os.name=="nt" or not cc:
            self.skipTest("requires host C compiler")
        with tempfile.TemporaryDirectory() as d:
            exe=Path(d)/"boot-session"
            subprocess.run([cc,"-Werror","-Wall","-Wextra","-O2","-std=c11","-no-pie",
                            "-fsanitize=undefined","-I",str(NATIVE),str(FIXTURE),
                            *(str(NATIVE/(n+".c")) for n in (*UNITS,"cuphead_unity_objects","cuphead_object_arena")),
                            "-o",str(exe)],check=True)
            for argc in range(1,12):
                argv=["fixture-mode"]*(argc-1)
                with self.subTest(mode=argc-1):
                    subprocess.run([str(exe),*argv],check=True)

    def test_title_sdk_pass_detaches_and_seals_after_partial_refusal(self):
        from tools.cuphead_builder.test_cuphead_pica_sprite_draw import HEADER
        cc=shutil.which("cc")
        if os.name=="nt" or not cc:
            self.skipTest("requires host C compiler")
        with tempfile.TemporaryDirectory() as d:
            d=Path(d)
            (d/"citro3d.h").write_text(HEADER,encoding="ascii")
            exe=d/"title-pass"
            subprocess.run([cc,"-Werror","-Wall","-Wextra","-O2","-std=c11","-no-pie",
                            "-D__3DS__","-DCUP_TITLE_PASS_TEST","-ffunction-sections","-fdata-sections",
                            "-Wl,--gc-sections","-fsanitize=undefined","-I",str(d),"-I",str(NATIVE),str(FIXTURE),
                            *(str(NATIVE/(n+".c")) for n in (*UNITS,"cuphead_unity_objects","cuphead_object_arena")),
                            "-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11 compiler")
    def test_same_contract_on_arm11(self):
        fixture="#define main host_case\n"+FIXTURE.read_text(encoding="ascii")+"\n#undef main\n"
        for argc in range(1,12):
            with self.subTest(mode=argc-1):
                run_private_arm11(fixture+f"int main(void) {{ return host_case({argc},0); }}",
                                  os.environ["ARM11_CC"],extra_sources=tuple(n+".c" for n in UNITS))
