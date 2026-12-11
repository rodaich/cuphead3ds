import pathlib,subprocess,tempfile,unittest
from native_unity_api_fixture import api_fixture_source,API_RUNTIME
from synthetic_scene_runtime import SCENE_RUNTIME,scene_bytes,FIXTURE_ROWS

class ApiTests(unittest.TestCase):
    def test_compiled_api_calls(self):
        with tempfile.TemporaryDirectory() as td:
            p=pathlib.Path(td)
            (p/"api.c").write_text(api_fixture_source())
            (p/"main.c").write_text(SCENE_RUNTIME+API_RUNTIME+
                "\nint main(int argc,char **argv){return argc==2?verify_unity_api(argv[1]):99;}\n")
            (p/"scene.bin").write_bytes(scene_bytes(FIXTURE_ROWS))
            subprocess.run(["cc","-std=c11","-O2","-Wall","-Wextra","-Werror","-Wno-unused-function",
                            str(p/"api.c"),str(p/"main.c"),"-o",str(p/"test")],check=True)
            self.assertEqual(subprocess.run([str(p/"test"),str(p/"scene.bin")]).returncode,0)
