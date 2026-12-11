import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest

from tools.cuphead_builder import test_cuphead_fixed_time as arm

NATIVE=Path(__file__).with_name("native")
SOURCES=[str(NATIVE/name) for name in ("cuphead_unity_registry_capacity_test.c","cuphead_object_arena.c",
                                      "cuphead_unity_objects.c")]


class UnityRegistryCapacityTests(unittest.TestCase):
    def test_host_keeps_old_tombstones_and_registers_a_new_actor(self):
        cc=shutil.which("gcc") or shutil.which("clang")
        if not cc or os.name=="nt":
            self.skipTest("requires a Unix C compiler")
        with tempfile.TemporaryDirectory() as tmp:
            exe=Path(tmp)/"registry"
            subprocess.run([cc,"-std=c11","-Wall","-Wextra","-Werror","-O2","-no-pie","-fsanitize=undefined",
                            *SOURCES,"-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11_CC")
    def test_arm11_keeps_old_tombstones_and_registers_a_new_actor(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            ld,elf=(folder/x for x in ("entry.ld","test.elf"))
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*shlex.split(os.environ["ARM11_CC"]),"-march=armv6k","-marm","-mfloat-abi=hard",
                "-mfpu=vfp","-ffreestanding","-nostdlib","-O2","-Wall","-Wextra","-Werror",
                f"-Wl,-e,main,-T,{ld}",*SOURCES,"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf,instruction_budget=1000000)
