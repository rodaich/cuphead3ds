import pathlib,subprocess,tempfile,unittest
from native_resource_fixture import resource_source,resource_operand,RESOURCE_RUNTIME
from native_string_fixture import STRING_RUNTIME,string_source
from cuphead_arm11_aot import Unsupported
class ResourceTests(unittest.TestCase):
    def test_checked_resource_lookup(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp)
            (p/"resource.c").write_text(resource_source())
            (p/"strings.c").write_text(string_source())
            (p/"main.c").write_text(STRING_RUNTIME+RESOURCE_RUNTIME+"\nint main(void){return verify_strings()||verify_resources();}\n")
            subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror",str(p/"resource.c"),str(p/"strings.c"),str(p/"main.c"),"-o",str(p/"test")],check=True)
            self.assertEqual(subprocess.run([str(p/"test")]).returncode,0)
    def test_rejects_unknown_or_unaudited_types(self):
        with self.assertRaises(Unsupported): resource_source(bound=set())
        for patch in ({"scope_assembly":"Other"},{"signature_hex":"1001011e0008"},{"instantiation_hex":"0a01120c"},{"instantiation_hex":"0a01120400"}):
            op=resource_operand("04");op.update(patch)
            with self.assertRaises(Unsupported): resource_source(operand=op)
