"""Exercise scene-generation button profiles without inventing a raw HID map."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest

try:
    from . import test_cuphead_fixed_time as arm
    from .cuphead_arm11_aot import REWIRED_PLAYER_TAG
except ImportError:
    import test_cuphead_fixed_time as arm
    from cuphead_arm11_aot import REWIRED_PLAYER_TAG

NATIVE=Path(__file__).with_name("native")
SOURCES=("cuphead_rewired_buttons_test.c","cuphead_rewired_buttons.c","cuphead_object_arena.c")


class RewiredButtonProviderTests(unittest.TestCase):
    def test_reserved_tag_matches_scoped_aot_ABI(self):
        inside=(NATIVE/"cuphead_rewired_buttons.h").read_text(encoding="ascii")
        self.assertIn(f"CUP_REWIRED_PLAYER_TAG UINT32_C(0x{REWIRED_PLAYER_TAG:08x})",inside)

    def test_host_UBSan(self):
        cc=shutil.which("cc")
        if not cc or os.name=="nt":
            self.skipTest("requires a Unix C compiler")
        with tempfile.TemporaryDirectory() as tmp:
            exe=Path(tmp)/"buttons"
            subprocess.run([cc,"-std=c11","-O2","-Wall","-Wextra","-Werror",
                            "-fsanitize=undefined","-fno-sanitize-recover=undefined","-I",str(NATIVE),
                            *(str(NATIVE/n) for n in SOURCES),"-o",str(exe)],check=True)
            self.assertEqual(subprocess.run([str(exe)],check=False).returncode,0)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_arm11_complete_immutable_button_frame(self):
        cc=shlex.split(os.environ["ARM11_CC"])
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ld=root/"entry.ld"
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            elf=root/"buttons.elf"
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                            "-std=c11","-ffreestanding","-nostdlib","-O2","-Wall","-Wextra","-Werror",
                            f"-Wl,-e,main,-T,{ld}","-I",str(NATIVE),
                            *(str(NATIVE/n) for n in SOURCES),"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)
