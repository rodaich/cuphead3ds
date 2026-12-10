"""Verify the PCM16 transport contract against real libctru declarations."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest

try:
    from . import test_cuphead_fixed_time as arm
except ImportError:
    import test_cuphead_fixed_time as arm

NATIVE=Path(__file__).with_name("native")
SOURCES=("cuphead_ndsp_pcm16_3ds_test.c","cuphead_ndsp_pcm16_3ds.c","cuphead_object_arena.c")
SDK=os.getenv("CUPHEAD_LIBCTRU_INCLUDE")


@unittest.skipUnless(SDK,"set CUPHEAD_LIBCTRU_INCLUDE to official libctru headers")
class NdspPcm16Tests(unittest.TestCase):
    def test_host_with_sdk_service_fixture(self):
        cc=shutil.which("cc")
        if not cc or os.name=="nt":
            self.skipTest("requires a Unix native C compiler")
        with tempfile.TemporaryDirectory() as tmp:
            exe=Path(tmp)/"ndsp"
            subprocess.run([cc,"-std=gnu11","-O2","-Wall","-Wextra","-Werror",
                            "-fsanitize=undefined","-fno-sanitize-recover=undefined",
                            "-isystem",SDK,"-I",str(NATIVE),*(str(NATIVE/n) for n in SOURCES),
                            "-o",str(exe)],check=True)
            self.assertEqual(subprocess.run([str(exe)],check=False).returncode,0)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_arm11_with_sdk_service_fixture(self):
        cc=shlex.split(os.environ["ARM11_CC"])
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ld=root/"entry.ld"
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            elf=root/"audio.elf"
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                            "-std=gnu11","-ffreestanding","-nostdlib","-O2","-Wall","-Wextra","-Werror",
                            f"-Wl,-e,main,-T,{ld}","-isystem",SDK,"-I",str(NATIVE),
                            *(str(NATIVE/n) for n in SOURCES),"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)
