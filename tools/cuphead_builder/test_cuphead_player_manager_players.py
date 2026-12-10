"""Exercise only the original PlayerManager.players dictionary subset."""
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
SOURCES=("cuphead_player_manager_players_test.c","cuphead_player_manager_players.c",
         "cuphead_object_arena.c","cuphead_unity_objects.c","cuphead_managed_string.c")


class PlayerManagerPlayersTests(unittest.TestCase):
    def test_host_with_undefined_behavior_checks(self):
        cc=shutil.which("cc")
        if not cc or os.name=="nt":
            self.skipTest("requires a Unix C compiler")
        with tempfile.TemporaryDirectory() as tmp:
            exe=Path(tmp)/"manager"
            subprocess.run([cc,"-std=c11","-O2","-Wall","-Wextra","-Werror","-fno-pie","-no-pie",
                            "-fsanitize=undefined","-fno-sanitize-recover=undefined","-I",str(NATIVE),
                            *(str(NATIVE/n) for n in SOURCES),"-o",str(exe)],check=True)
            result=subprocess.run([str(exe)],check=False)
            self.assertEqual(result.returncode,0)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_arm11_original_dictionary_lifecycle_subset(self):
        cc=shlex.split(os.environ["ARM11_CC"])
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ld=root/"entry.ld"
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            elf=root/"manager.elf"
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                            "-ffreestanding","-nostdlib","-O2","-Wall","-Wextra","-Werror",
                            f"-Wl,-e,main,-T,{ld}","-I",str(NATIVE),
                            *(str(NATIVE/n) for n in SOURCES),"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)
