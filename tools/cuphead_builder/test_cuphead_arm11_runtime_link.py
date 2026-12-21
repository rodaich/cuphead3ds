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
        self.assertNotIn("cuphead_opening_vertex_gpu.c",units)
        self.assertNotIn("cuphead_opening_submit_gpu.c",units)
        self.assertIn("cuphead_opening_sampler.c",units)
        self.assertIn("cuphead_opening_vertex_pack.c",units)
        self.assertIn("cuphead_opening_uniform_source.c",units)
        self.assertIn("cuphead_opening_material.c",units)
        self.assertNotIn("cuphead_settings_pref_store.c",units)
        self.assertNotIn("cuphead_boot_settings_session.c",units)
        self.assertNotIn("cuphead_start_fx_payload_stdio.c",units)
        self.assertIn("cuphead_start_fx_payload.c",units)
        self.assertIn("cuphead_start_title_coroutine.c",units)
        self.assertIn("cuphead_boot_prefab_structure.c",units)

    def test_opening_tables_are_explicit_private_inputs(self):
        self.assertEqual(link.PRIVATE_OPENING_INPUTS, {
            "cup_original_boot_time_authored",
            "cup_original_opening_material_keys", "cup_original_opening_material_passes",
            "cup_original_opening_named", "cup_original_opening_vertex_specs",
            "cup_original_opening_cpu_vertices", "cup_original_opening_fragments",
            "cup_original_opening_fragment_constants",
            "cup_original_opening_sample_programs", "cup_original_screen_fx_samplers",
            "cup_original_opening_grain_source", "cup_original_opening_shader_identity",
            "cup_original_opening_blur_source", "cup_original_opening_blur_shader_identity",
            "cup_original_opening_blur_cpu_vertices", "cup_original_opening_blur_fragments",
            "cup_original_opening_blur_render_binding", "cup_original_opening_blur_draw_bindings",
        })
        self.assertTrue(link.PRIVATE_OPENING_INPUTS <= link.PRIVATE_INPUTS)
        self.assertNotIn("cup_original_opening_unknown", link.PRIVATE_INPUTS)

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
                            "extern void cup_aot_06000a17(unsigned char *);\n"
                            "int entry(unsigned char *t) { cup_aot_06000a17(t); "
                            "return cup_levels_verified_source[0]; }\n")
            cc=shlex.split(os.environ.get("ARM11_RUNTIME_CC","arm-none-eabi-gcc"))
            nm=("arm-none-eabi-nm",)
            self.assertEqual(link.build(cc,nm,directory=path),(1,2,0))

            def verified(original,receipt,output):
                self.assertEqual((original,receipt),(path/"original",path/"receipt"))
                output.write_text('#include "cuphead_levels_values.h"\n'
                                  "const uint32_t cup_levels_verified_source[CUP_LEVELS_ARRAY_COUNT]={42};\n")
            out=path/"private.o"
            with patch("tools.cuphead_builder.cuphead_levels_private_data.generate",side_effect=verified):
                self.assertEqual(link.build(cc,nm,out,path,specialize=(path/"original",path/"receipt")),
                                 (2,1,0))
                self.assertEqual(out.read_bytes()[:4],b"\x7fELF")
                self.assertEqual(link.undefined_symbols(nm,out),{"cup_aot_06000a17"})
                with self.assertRaises(FileExistsError):
                    link.build(cc,nm,out,path,specialize=(path/"original",path/"receipt"))
            out.unlink()
            with patch("tools.cuphead_builder.cuphead_levels_private_data.generate",
                       side_effect=ValueError("invalid_fixture_receipt")):
                with self.assertRaisesRegex(ValueError,"invalid_fixture_receipt"):
                    link.build(cc,nm,out,path,specialize=(path/"original",path/"receipt"))
                self.assertFalse(out.exists())

    @unittest.skipUnless(shutil.which("arm-none-eabi-gcc") and shutil.which("arm-none-eabi-nm"),
                         "requires ARM GNU cross tools")
    def test_other_unbound_aot_methods_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            (path/"unit.c").write_text("extern void cup_aot_06000a18(void);\n"
                                      "void entry(void) { cup_aot_06000a18(); }\n")
            with self.assertRaisesRegex(ValueError,"unresolved_arm11_core_symbols: cup_aot_06000a18"):
                link.build(("arm-none-eabi-gcc",),("arm-none-eabi-nm",),directory=path)

    @unittest.skipUnless(shutil.which("arm-none-eabi-gcc") and shutil.which("arm-none-eabi-nm"),
                         "requires ARM GNU cross tools")
    def test_armv6_variable_division_links_compiler_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            (path/"unit.c").write_text("unsigned divide(unsigned a, unsigned b) { return a / b; }\n")
            out=path/"runtime.o"
            link.build(("arm-none-eabi-gcc",),("arm-none-eabi-nm",),out,directory=path)
            self.assertNotIn("__aeabi_uidiv",link.undefined_symbols(("arm-none-eabi-nm",),out))

    @unittest.skipUnless(shutil.which("arm-none-eabi-gcc") and shutil.which("arm-none-eabi-nm"),
                         "requires ARM GNU cross tools")
    def test_freestanding_math_requirements_are_explicit(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            source=path/"unit.c"
            source.write_text("extern float floorf(float); extern float fabsf(float);\n"
                              "float entry(float v) { return floorf(v)+fabsf(v); }\n")
            out=path/"runtime.o"
            cc=("arm-none-eabi-gcc",)
            nm=("arm-none-eabi-nm",)
            self.assertEqual(link.build(cc,nm,out,directory=path),(1,0,2))
            self.assertEqual(link.undefined_symbols(nm,out),{"floorf","fabsf"})
            source.write_text("extern float missing_math(float);\n"
                              "float entry(float v) { return missing_math(v); }\n")
            with self.assertRaisesRegex(ValueError,"unresolved_arm11_core_symbols: missing_math"):
                link.build(cc,nm,directory=path)

    @unittest.skipUnless(shutil.which("arm-none-eabi-gcc") and shutil.which("arm-none-eabi-nm"),
                         "requires ARM GNU cross tools")
    def test_generated_render_provider_remains_a_private_requirement(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            source=path/"unit.c"
            source.write_text("extern int cup_start_fx_render_original(void);\n"
                              "int entry(void) { return cup_start_fx_render_original(); }\n")
            out=path/"runtime.o"
            cc=("arm-none-eabi-gcc",)
            nm=("arm-none-eabi-nm",)
            self.assertEqual(link.build(cc,nm,out,directory=path),(1,1,0))
            self.assertEqual(link.undefined_symbols(nm,out),{"cup_start_fx_render_original"})
            source.write_text("extern int cup_start_fx_render_unknown(void);\n"
                              "int entry(void) { return cup_start_fx_render_unknown(); }\n")
            with self.assertRaisesRegex(ValueError,"unresolved_arm11_core_symbols: cup_start_fx_render_unknown"):
                link.build(cc,nm,directory=path)
