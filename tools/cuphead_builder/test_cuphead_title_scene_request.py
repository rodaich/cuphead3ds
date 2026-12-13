import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11

NATIVE=Path(__file__).with_name("native")
UNITS=("cuphead_title_scene_request_test","cuphead_title_scene_request","cuphead_scene_destination_async",
       "cuphead_scene_destination_world","cuphead_scene_handoff","cuphead_scene_membership",
       "cuphead_boot_statics","cuphead_managed_string","cuphead_unity_objects","cuphead_object_arena")


class TitleSceneRequestTest(unittest.TestCase):
    def test_only_original_pending_ticket_can_publish_and_activate_title(self):
        cc=shutil.which("cc")
        if os.name=="nt" or not cc:
            self.skipTest("requires host C compiler")
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"title-request"
            subprocess.run([cc,"-Werror","-Wall","-Wextra","-O2","-std=c11","-no-pie",
                            "-fsanitize=undefined","-I",str(NATIVE),
                            *(str(NATIVE/(n+".c")) for n in UNITS),"-o",str(path)],check=True)
            subprocess.run([str(path)],check=True)
            subprocess.run([str(path),"replace-during-activation"],check=True)


    @unittest.skipUnless(os.getenv("ARM11_CC"), "set ARM11_CC")
    def test_arm11_scene_lifecycle_and_replacement(self):
        fixture=(NATIVE/(UNITS[0]+".c")).read_text(encoding="ascii")
        sources=tuple(n+".c" for n in UNITS[1:]
                      if n not in ("cuphead_unity_objects","cuphead_object_arena"))
        for argc in (1,2):
            with self.subTest(replace_during_activation=argc==2):
                run_private_arm11("#define main host_case\n"+fixture+
                                  f"\n#undef main\nint main(void) {{ return host_case({argc},0); }}\n",
                                  os.environ["ARM11_CC"],extra_sources=sources)


if __name__=="__main__":
    unittest.main()
