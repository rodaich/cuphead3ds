import pathlib,subprocess,tempfile,unittest
from native_coroutine_fixture import coroutine_source,COROUTINE_RUNTIME
from native_unity_api_fixture import api_fixture_source,API_RUNTIME
from synthetic_scene_runtime import SCENE_RUNTIME,scene_bytes,FIXTURE_ROWS

class CoroutineTests(unittest.TestCase):
    def test_compiled_coroutines(self):
        with tempfile.TemporaryDirectory() as td:
            p=pathlib.Path(td)
            (p/"co.c").write_text(coroutine_source())
            (p/"api.c").write_text(api_fixture_source())
            (p/"main.c").write_text(SCENE_RUNTIME+API_RUNTIME+COROUTINE_RUNTIME+
                "\nint main(int argc,char **argv){return argc==2?verify_coroutines(argv[1]):99;}\n")
            (p/"scene.bin").write_bytes(scene_bytes(FIXTURE_ROWS))
            subprocess.run(["cc","-std=c11","-O2","-Wall","-Wextra","-Werror","-Wno-unused-function",
                            str(p/"co.c"),str(p/"api.c"),str(p/"main.c"),"-o",str(p/"test")],check=True)
            self.assertEqual(subprocess.run([str(p/"test"),str(p/"scene.bin")]).returncode,0)
