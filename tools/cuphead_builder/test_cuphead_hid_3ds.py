"""SDK input edge/poll semantics; no controller mapping or real device run."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest

from tools.cuphead_builder import test_cuphead_fixed_time as arm

NATIVE=Path(__file__).with_name("native")
SDK=os.getenv("CUPHEAD_LIBCTRU_INCLUDE")
SOURCES=tuple(str(NATIVE/n) for n in ("cuphead_hid_3ds.c","cuphead_hid_3ds_test.c","cuphead_object_arena.c"))


@unittest.skipUnless(SDK,"requires official libctru include directory")
class Hid3dsTests(unittest.TestCase):
    @unittest.skipUnless(os.name!="nt" and shutil.which("cc"),"requires Unix C compiler")
    def test_host_preserves_same_frame_edges_and_rejects_stale_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"fixture"
            subprocess.run(["cc","-std=gnu11","-O2","-Wall","-Wextra","-Werror","-fsanitize=undefined",
                            "-isystem",SDK,*SOURCES,"-o",str(out)],check=True)
            subprocess.run([str(out)],check=True)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM compiler")
    def test_arm11_preserves_same_frame_edges_and_rejects_stale_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp)
            out,ld=tmp/"hid.elf",tmp/"entry.ld"
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*shlex.split(os.environ["ARM11_CC"]),"-march=armv6k","-marm",
                            "-mfloat-abi=hard","-mfpu=vfp","-std=gnu11","-ffreestanding","-nostdlib",
                            "-Wall","-Wextra","-Werror","-O2","-isystem",SDK,
                            f"-Wl,-e,main,-T,{ld}",*SOURCES,"-o",str(out)],check=True)
            arm.FixedTimeTests.run_elf(self,out)
