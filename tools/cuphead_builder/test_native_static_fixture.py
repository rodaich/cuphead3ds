import pathlib,subprocess,tempfile,unittest
from native_static_fixture import static_source,STATIC_RUNTIME,BINDINGS
from cuphead_arm11_aot import Unsupported
class StaticTests(unittest.TestCase):
    def test_native_static_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp)
            (p/"aot.c").write_text(static_source())
            (p/"main.c").write_text(STATIC_RUNTIME+"\nint main(void){return verify_statics();}\n")
            subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror",str(p/"aot.c"),str(p/"main.c"),"-o",str(p/"test")],check=True)
            self.assertEqual(subprocess.run([str(p/"test")]).returncode,0)
    def test_unverified_binding_rejected(self):
        with self.assertRaises(Unsupported): static_source({})
        for patch in ({"static":False},{"init_only":True},{"owner_token":"0x02000002"},{"signature_hex":"060d"},{"symbol":"Other::count"}):
            bindings={k:dict(v) for k,v in BINDINGS.items()}
            bindings["0x04000001"].update(patch)
            with self.assertRaises(Unsupported): static_source(bindings)
