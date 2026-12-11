"""Run native scene loader against valid and malformed synthetic scenes."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from synthetic_scene_runtime import SCENE_RUNTIME, SCENE_FIXTURE, FIXTURE_ROWS, scene_bytes
from test_arm_object import fixture_source


class SceneRuntimeTests(unittest.TestCase):
    def test_scene_lifecycle_and_invalid_inputs(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            _, src = fixture_source()
            (root/"generated.c").write_text(src)
            (root/"main.c").write_text(SCENE_RUNTIME+SCENE_FIXTURE+r"""
unsigned int cup_rt_typeof(const unsigned char *o) { return o ? 0x02000001u : 0; }
int main(int argc, char **argv) { return argc == 2 ? verify_scene_boot(argv[1]) : 48; }
""")
            exe = root/"verify"
            subprocess.run(["cc","-std=c11","-O2","-Wall","-Wextra","-Werror",
                            str(root/"generated.c"),str(root/"main.c"),"-o",str(exe)],check=True)
            valid = scene_bytes(FIXTURE_ROWS)
            rows = list(FIXTURE_ROWS)
            tests = [
                ("valid",valid,0), ("missing",None,40),
                ("truncated",valid[:-1],41), ("extra",valid+b"x",41),
                ("bad-magic",b"BAD!"+valid[4:],41),
                ("crc",valid[:-1]+bytes([valid[-1]^1]),42),
                ("duplicate",scene_bytes([rows[0],(1,2,0,1,20),*rows[2:]]),43),
                ("cycle",scene_bytes([(1,1,0,1,10),*rows[1:]]),43),
                ("unknown-type",scene_bytes([rows[0],(2,99,0,1,20),*rows[2:]]),45),
                ("wrong-state",scene_bytes([rows[0],(2,2,0,1,21),*rows[2:]]),47),
                ("bad-active",scene_bytes([rows[0],(2,2,0,2,20),*rows[2:]]),43),
            ]
            for name,data,status in tests:
                with self.subTest(name=name):
                    path=root/name
                    if data is not None:
                        path.write_bytes(data)
                    self.assertEqual(subprocess.run([str(exe),str(path)]).returncode,status)
