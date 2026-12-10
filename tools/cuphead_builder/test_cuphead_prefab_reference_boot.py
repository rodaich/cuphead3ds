"""Verify prefab reference fixups are all-or-nothing on controlled native layouts."""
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
FILES=[str(NATIVE/n) for n in ("cuphead_prefab_reference_boot_test.c","cuphead_prefab_reference_boot.c",
                              "cuphead_object_arena.c","cuphead_unity_objects.c")]


class PrefabReferenceBootTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("cc"),
                         "fixture needs Linux low-address non-PIE executable")
    def test_native_host_transaction(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe=Path(tmp)/"pub"
            subprocess.run(["cc","-std=c11","-O2","-Wall","-Wextra","-Werror","-no-pie",
                            "-fsanitize=undefined","-fno-sanitize-recover=all",*FILES,"-o",str(exe)],check=True)
            self.assertEqual(subprocess.run([str(exe)],timeout=10).returncode,0)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_native_arm11_transaction(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); ld=root/"entry.ld"; elf=root/"pub.elf"
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            subprocess.run([*shlex.split(os.environ["ARM11_CC"]),"-march=armv6k","-marm","-mfloat-abi=hard",
                            "-mfpu=vfp","-ffreestanding","-nostdlib","-O2","-Wall","-Wextra","-Werror",
                            f"-Wl,-e,main,-T,{ld}",*FILES,"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)
