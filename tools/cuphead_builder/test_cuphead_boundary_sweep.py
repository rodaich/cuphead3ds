"""Exercise the scoped planar boundary sweep on host and ARM11."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

try:
    from . import test_cuphead_fixed_time as arm
except ImportError:
    import test_cuphead_fixed_time as arm

NATIVE=Path(__file__).with_name("native")
CASES=[
    ("cuphead_boundary_sweep_test.c","cuphead_boundary_sweep.c"),
    ("cuphead_boundary_sweep_domain_test.c","cuphead_boundary_sweep.c",
     "cuphead_boundary_sweep_domain.c","cuphead_object_arena.c","cuphead_unity_objects.c",
     "cuphead_unity_create.c","cuphead_managed_string.c","cuphead_unity_physics_state.c"),
]


class BoundarySweepTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("cc"),
                         "fixture needs Linux and a C compiler")
    def test_native_host_sweep(self):
        with tempfile.TemporaryDirectory() as tmp:
            for case in CASES:
                with self.subTest(case=case[0]):
                    exe=Path(tmp)/"sweep"
                    subprocess.run(["cc","-std=c11","-O2","-Wall","-Wextra","-Werror","-no-pie",
                                    "-fsanitize=undefined","-fno-sanitize-recover=all",
                                    *(str(NATIVE/n) for n in case),"-o",str(exe)],check=True)
                    self.assertEqual(subprocess.run([str(exe)],timeout=10).returncode,0)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_native_arm11_sweep(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); ld=root/"entry.ld"; elf=root/"sweep.elf"
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            for case in CASES:
                with self.subTest(case=case[0]):
                    subprocess.run([*shlex.split(os.environ["ARM11_CC"]),"-march=armv6k","-marm","-mfloat-abi=hard",
                                    "-mfpu=vfp","-ffreestanding","-nostdlib","-O2","-Wall","-Wextra","-Werror",
                                    f"-Wl,-e,main,-T,{ld}",*(str(NATIVE/n) for n in case),"-o",str(elf)],check=True)
                    arm.FixedTimeTests.run_elf(self,elf)
