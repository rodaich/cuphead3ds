"""Cross-link a private generated input only after provenance generation."""
from contextlib import redirect_stderr
import io
import os
from pathlib import Path
import shlex
import shutil
import tempfile
import unittest
from unittest.mock import patch

from tools.cuphead_builder import cuphead_arm11_runtime_link as link


class Arm11RuntimeLinkTests(unittest.TestCase):
    def test_preferences_adapters_are_not_part_of_freestanding_core(self):
        units={p.name for p in link.sources(link.NATIVE)}
        self.assertNotIn("cuphead_settings_pref_store.c",units)
        self.assertNotIn("cuphead_boot_settings_session.c",units)
        self.assertNotIn("cuphead_start_fx_payload_stdio.c",units)
        self.assertIn("cuphead_start_fx_payload.c",units)
        self.assertIn("cuphead_start_title_coroutine.c",units)
        self.assertIn("cuphead_boot_prefab_structure.c",units)

    def test_specialization_requires_both_source_and_receipt(self):
        for arg in ("--installation", "--private-levels-receipt"):
            with self.subTest(arg=arg), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
                link.main([arg,"missing"])
            self.assertEqual(raised.exception.code,2)

    @unittest.skipUnless(shutil.which("arm-none-eabi-gcc") and shutil.which("arm-none-eabi-nm"),
                         "requires ARM GNU cross tools")
    def test_private_source_resolution_removes_only_its_link_requirement(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            file=path/"unit.c"
            file.write_text("extern const unsigned int cup_levels_verified_source[];\n"
                            "int entry(void) { return cup_levels_verified_source[0]; }\n")
            cc=shlex.split(os.environ.get("ARM11_RUNTIME_CC","arm-none-eabi-gcc"))
            nm=("arm-none-eabi-nm",)
            self.assertEqual(link.build(cc,nm,directory=path),(1,1,0))

            def verified(original,receipt,output):
                self.assertEqual((original,receipt),(path/"original",path/"receipt"))
                output.write_text('#include "cuphead_levels_values.h"\n'
                                  "const uint32_t cup_levels_verified_source[CUP_LEVELS_ARRAY_COUNT]={42};\n")
            out=path/"private.o"
            with patch("tools.cuphead_builder.cuphead_levels_private_data.generate",side_effect=verified):
                self.assertEqual(link.build(cc,nm,out,path,specialize=(path/"original",path/"receipt")),
                                 (2,0,0))
                self.assertEqual(out.read_bytes()[:4],b"\x7fELF")
                with self.assertRaises(FileExistsError):
                    link.build(cc,nm,out,path,specialize=(path/"original",path/"receipt"))
            out.unlink()
            with patch("tools.cuphead_builder.cuphead_levels_private_data.generate",
                       side_effect=ValueError("invalid_fixture_receipt")):
                with self.assertRaisesRegex(ValueError,"invalid_fixture_receipt"):
                    link.build(cc,nm,out,path,specialize=(path/"original",path/"receipt"))
                self.assertFalse(out.exists())
