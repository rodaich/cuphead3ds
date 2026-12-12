import pathlib,subprocess,tempfile,unittest,os
from native_object_fixture import object_source,OBJECT_RUNTIME
class ObjectTests(unittest.TestCase):
    def test_native_constructor_and_arena(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp)
            (p/"object.c").write_text(object_source())
            (p/"main.c").write_text(OBJECT_RUNTIME+"\nint main(void){return verify_objects();}\n")
            # The fixture deliberately checks a 32-bit ARM arena ABI.
            # PE64 normally maps its image above 4 GiB; use a fixed low
            # base for this isolated host test, never for the release binary.
            low_address_flags = (["-Wl,--disable-dynamicbase,--image-base,0x400000"]
                                 if os.name == "nt" else ["-no-pie"])
            subprocess.run(["cc",*low_address_flags,"-std=c11","-Wall","-Wextra","-Werror",
                            str(p/"object.c"),str(p/"main.c"),"-o",str(p/"test")],check=True)
            self.assertEqual(subprocess.run([str(p/"test")]).returncode,0)
