"""Root Pack destination-to-resident-page bridge on host and ARM11."""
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
SOURCES=[str(NATIVE/name) for name in ("cuphead_root_pack_draw_test.c","cuphead_scene_membership.c",
                                      "cuphead_object_arena.c","cuphead_unity_objects.c","cuphead_scene_component_query.c",
                                      "cuphead_scene_destination_world.c","cuphead_scene_destination_async.c",
                                      "cuphead_scene_handoff.c",
                                      "cuphead_managed_string.c","cuphead_root_pack_draw.c",
                                      "cuphead_pica_tex_upload.c","cuphead_pica_page_residency.c",
                                      "cuphead_stage_sprite_pages.c","cuphead_unity_sprite_links.c",
                                      "cuphead_unity_sprite_state.c")]


class RootPackDrawTests(unittest.TestCase):
    def test_host_active_scene_and_page_binding(self):
        cc=shutil.which("gcc") or shutil.which("clang")
        if not cc or os.name=="nt":
            self.skipTest("requires a Unix native C compiler")
        with tempfile.TemporaryDirectory() as tmp:
            exe=Path(tmp)/"membership"
            subprocess.run([cc,"-std=c11","-Wall","-Wextra","-Werror","-O2","-fsanitize=undefined","-no-pie",
                            f"-I{NATIVE}",*SOURCES,"-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_arm11_active_scene_and_page_binding(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp); ld=path/"entry.ld"; elf=path/"check.elf"
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            subprocess.run([*shlex.split(os.environ["ARM11_CC"]),"-march=armv6k","-marm","-mfloat-abi=hard",
                            "-mfpu=vfp","-ffreestanding","-nostdlib","-O2",f"-I{NATIVE}",
                            f"-Wl,-e,main,-T,{ld}",*SOURCES,"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)
