import pathlib,subprocess,tempfile,unittest
from native_interface_fixture import interface_source,INTERFACE_RUNTIME,A,B,I
from cuphead_arm11_aot import Unsupported
class InterfaceReturnTests(unittest.TestCase):
    def test_pointer_preserving_interface_return(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp)
            (p/"interface.c").write_text(interface_source())
            (p/"main.c").write_text("#include <stddef.h>\n"+INTERFACE_RUNTIME+"\nint main(void){return verify_interfaces();}\n")
            subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror",str(p/"interface.c"),str(p/"main.c"),"-o",str(p/"test")],check=True)
            self.assertEqual(subprocess.run([str(p/"test")]).returncode,0)
    def test_reject_unverified_and_unrelated_returns(self):
        for bindings,wrong in [(set(),False),({(A,I)},True),({(B,I)},False),({(A,A)},False)]:
            with self.assertRaises(Unsupported): interface_source(bindings,wrong)
