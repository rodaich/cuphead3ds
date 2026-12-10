"""Exercise the original player-clone orchestrator with controlled services."""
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
SOURCES=[str(NATIVE/name) for name in ("cuphead_player_prefab_provider_test.c","cuphead_player_prefab_provider.c",
                                      "cuphead_player_instantiate.c","cuphead_prefab_materialize.c",
                                      "cuphead_prefab_reference_boot.c","cuphead_object_arena.c",
                                      "cuphead_unity_objects.c")]


class PlayerPrefabProviderTests(unittest.TestCase):
    def test_native_host_provider_order_and_fail_closed(self):
        cc=shutil.which("gcc") or shutil.which("clang")
        if not cc or os.name=="nt":
            self.skipTest("requires a Unix native C compiler")
        with tempfile.TemporaryDirectory() as tmp:
            exe=Path(tmp)/"prefab"
            subprocess.run([cc,"-std=c11","-Wall","-Wextra","-Werror","-O2","-no-pie","-fsanitize=undefined",
                            f"-I{NATIVE}",*SOURCES,"-o",str(exe)],check=True)
            self.assertEqual(subprocess.run([str(exe)],check=False).returncode,0)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_native_arm11_provider_order_and_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp); ld=path/"entry.ld"; elf=path/"check.elf"
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            subprocess.run([*shlex.split(os.environ["ARM11_CC"]),"-march=armv6k","-marm","-mfloat-abi=hard",
                            "-mfpu=vfp","-ffreestanding","-nostdlib","-O2",f"-I{NATIVE}",
                            f"-Wl,-e,main,-T,{ld}",*SOURCES,"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)
