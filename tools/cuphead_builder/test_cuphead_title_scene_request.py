import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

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


if __name__=="__main__":
    unittest.main()
