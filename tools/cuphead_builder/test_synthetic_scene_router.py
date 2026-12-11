import subprocess,tempfile,unittest
from pathlib import Path
from synthetic_scene_runtime import SCENE_RUNTIME
from synthetic_scene_router import ROUTER_RUNTIME,ROUTER_FIXTURE,route_files

class RouterTests(unittest.TestCase):
    def test_four_independent_scene_transitions(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)
            for name,data in route_files().items(): (p/name).write_bytes(data)
            (p/"main.c").write_text(SCENE_RUNTIME+ROUTER_RUNTIME+ROUTER_FIXTURE+
                "\nint main(int argc,char**argv){return argc==7?verify_router(argv[1],argv[2],argv[3],argv[4],argv[5],argv[6]):119;}\n")
            subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror",str(p/"main.c"),"-o",str(p/"test")],check=True)
            args=[str(p/"test")]+[str(p/f"synthetic-route-{i}.bin") for i in (10,20,30,40)]+[str(p/"missing"),str(p/"synthetic-route-fail.bin")]
            self.assertEqual(subprocess.run(args).returncode,0)
            # A missing scene must not count as a completed transition.
            (p/"synthetic-route-30.bin").unlink()
            self.assertNotEqual(subprocess.run(args).returncode,0)
