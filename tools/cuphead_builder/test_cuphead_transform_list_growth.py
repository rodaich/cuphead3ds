"""Host and ARM11 fixture for grow-on-demand List<Transform> storage."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest


class TransformListGrowthTests(unittest.TestCase):
    @staticmethod
    def fixture():
        native = Path(__file__).with_name("native")
        source = [native / name for name in (
            "cuphead_transform_list_growth_test.c", "cuphead_transform_list_growth.c",
            "cuphead_transform_list.c", "cuphead_ref_list.c",
            "cuphead_object_arena.c", "cuphead_unity_objects.c", "cuphead_managed_string.c"
        )]
        return native, list(map(str, source))

    def test_host_growth_order_tombstones_and_oom(self):
        cc = os.environ.get("CC")
        compiler = shlex.split(cc) if cc else [shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")]
        if not compiler or not compiler[0]:
            self.skipTest("native C compiler unavailable")
        native, source = self.fixture()
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / ("transform-growth-test.exe" if os.name == "nt" else "transform-growth-test")
            subprocess.run([*compiler, "-std=c11", "-Wall", "-Wextra", "-Werror",
                            f"-I{native}", *source, "-o", str(exe)], check=True)
            result = subprocess.run([str(exe)], check=False)
            self.assertEqual(result.returncode, 0, f"fixture failed at line {result.returncode}")

    @unittest.skipUnless(os.getenv("ARM11_CC"), "set ARM11_CC")
    def test_arm11_growth_order_tombstones_and_oom(self):
        try:
            from .test_cuphead_fixed_time import FixedTimeTests
        except ImportError:
            from test_cuphead_fixed_time import FixedTimeTests
        native, source = self.fixture()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            linker = path / "fixture.ld"
            linker.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n", encoding="ascii")
            elf = path / "fixture.elf"
            subprocess.run([*shlex.split(os.environ["ARM11_CC"]), "-march=armv6k", "-marm",
                            "-mfloat-abi=hard", "-mfpu=vfp", "-ffreestanding", "-nostdlib",
                            "-O2", f"-I{native}", f"-Wl,-e,main,-T,{linker}",
                            *source, "-o", str(elf)], check=True)
            FixedTimeTests.run_elf(self, elf)
