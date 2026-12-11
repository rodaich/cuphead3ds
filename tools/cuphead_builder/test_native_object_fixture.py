import pathlib,subprocess,tempfile,unittest
from native_object_fixture import object_source,OBJECT_RUNTIME
class ObjectTests(unittest.TestCase):
    def test_native_constructor_and_arena(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp)
            (p/"object.c").write_text(object_source())
            (p/"main.c").write_text(OBJECT_RUNTIME+"\nint main(void){return verify_objects();}\n")
            subprocess.run(["cc","-no-pie","-std=c11","-Wall","-Wextra","-Werror",
                            str(p/"object.c"),str(p/"main.c"),"-o",str(p/"test")],check=True)
            self.assertEqual(subprocess.run([str(p/"test")]).returncode,0)
