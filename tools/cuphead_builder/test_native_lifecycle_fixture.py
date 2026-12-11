import pathlib
import subprocess
import tempfile
import unittest
from native_lifecycle_fixture import callback_source, native_scene_fixture
from synthetic_scene_runtime import SCENE_RUNTIME, FIXTURE_ROWS, scene_bytes

class NativeLifecycleTests(unittest.TestCase):
    def test_compiled_instance_callbacks(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp)
            (p/"callbacks.c").write_text(callback_source())
            (p/"main.c").write_text(SCENE_RUNTIME+native_scene_fixture()+
                "\nint main(int argc,char **argv){return argc==2?verify_scene_boot(argv[1]):99;}\n")
            (p/"scene.bin").write_bytes(scene_bytes(FIXTURE_ROWS))
            subprocess.run(["cc","-std=c11","-O2","-Wall","-Wextra","-Werror",
                            str(p/"callbacks.c"),str(p/"main.c"),"-o",str(p/"test")],check=True)
            self.assertEqual(subprocess.run([str(p/"test"),str(p/"scene.bin")]).returncode,0)
