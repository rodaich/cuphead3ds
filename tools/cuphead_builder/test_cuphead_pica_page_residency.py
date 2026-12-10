"""Check GPU residency budget and explicit-fence lifetime using a host ledger."""
from pathlib import Path
import os
import shlex
import shutil
import subprocess
import tempfile
import unittest

NATIVE=Path(__file__).resolve().parent/"native"


class PicaPageResidencyTests(unittest.TestCase):
    def test_host_ledger(self):
        cc=shutil.which("cc") or shutil.which("clang")
        if not cc:
            self.skipTest("host C compiler unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            binary=Path(tmp)/"ledger.exe"
            subprocess.run([cc,"-std=c11","-Wall","-Wextra","-Werror",
                            *(str(NATIVE/f) for f in ("cuphead_pica_page_residency.c",
                              "cuphead_pica_tex_upload.c","cuphead_pica_page_residency_test.c")),
                            "-o",str(binary)],check=True)
            subprocess.run([str(binary)],check=True)

    def test_arm11_compile(self):
        cc=shlex.split(os.getenv("ARM11_CC",""))
        if not cc:
            self.skipTest("ARM11 C compiler unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("cuphead_pica_page_residency.c","cuphead_pica_tex_upload.c","cuphead_stage_sprite_pages.c"):
                output=Path(tmp)/(name+".o")
                subprocess.run([*cc,"-march=armv6k","-std=c11","-ffreestanding",
                                "-Wall","-Wextra","-Werror","-c",str(NATIVE/name),"-o",str(output)],
                               check=True)
                data=output.read_bytes()
                self.assertEqual(data[:6],b"\x7fELF\x01\x01")
                self.assertEqual(data[18:20],b"\x28\x00")  # EM_ARM.
