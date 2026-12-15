"""Run verified affine sprite projection on desktop and simulated ARM11."""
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
SOURCES=[str(NATIVE/n) for n in ("cuphead_sprite_projection_test.c","cuphead_sprite_projection.c",
    "cuphead_opening_camera_projection.c","cuphead_unity_scene_view_state.c","cuphead_unity_sprite_state.c","cuphead_unity_objects.c",
    "cuphead_object_arena.c","cuphead_unity_sprite_links.c")]


class SpriteProjectionTests(unittest.TestCase):
    def test_host_pose_and_projection(self):
        cc=shutil.which("gcc") or shutil.which("clang")
        if not cc or os.name=="nt":
            self.skipTest("requires Unix native C compiler")
        with tempfile.TemporaryDirectory() as tmp:
            exe=Path(tmp)/"projection"
            subprocess.run([cc,"-std=c11","-Wall","-Wextra","-Werror","-O2","-no-pie",
                            "-fsanitize=undefined",*SOURCES,"-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_arm11_pose_and_projection(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); ld=p/"entry.ld"; elf=p/"witness.elf"
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            subprocess.run([*shlex.split(os.environ["ARM11_CC"]),"-march=armv6k","-marm","-mfloat-abi=hard",
                "-mfpu=vfp","-ffreestanding","-nostdlib","-fno-builtin","-O2","-Wall","-Wextra","-Werror",
                f"-Wl,-e,main,-T,{ld}",*SOURCES,"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)
