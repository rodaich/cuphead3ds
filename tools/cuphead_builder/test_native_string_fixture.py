import pathlib,subprocess,tempfile,unittest
from native_string_fixture import string_source,STRING_RUNTIME
class StringTests(unittest.TestCase):
    def test_native_string_tokens(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp)
            (p/"aot.c").write_text(string_source())
            (p/"main.c").write_text(STRING_RUNTIME+"\nint main(void){return verify_strings();}\n")
            subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror",str(p/"aot.c"),str(p/"main.c"),"-o",str(p/"test")],check=True)
            self.assertEqual(subprocess.run([str(p/"test")]).returncode,0)
