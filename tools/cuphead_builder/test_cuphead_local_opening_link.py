"""Exercise the real ELF linker with controlled inputs; game outputs are never test fixtures."""
import os
from pathlib import Path
import shlex
import tempfile
import unittest

from . import cuphead_local_opening_link as opening
from . import cuphead_private_object_bind as elf
from . import cuphead_arm11_runtime_link as runtime


@unittest.skipUnless(os.getenv("ARM11_CC") and os.getenv("ARM11_NM"),
                     "requires local ARM compiler and symbol tool")
class LocalOpeningLinkTests(unittest.TestCase):
    def test_shader_group_has_exact_arm_relocatable_exports_and_imports(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            src = d / "kernel.c"
            another = d / "bindings.c"
            src.write_text("extern unsigned data; unsigned kernel(void) { return data; }\n")
            another.write_text("unsigned data = 9; extern void host(void); void helper(void) { host(); }\n")
            cc = shlex.split(os.environ["ARM11_CC"])
            nm = shlex.split(os.environ["ARM11_NM"])
            combined = d / "opening.o"
            opening.shader_object(cc, (src, another), d, combined)
            self.assertEqual(elf.definitions(nm, combined), ({"data", "kernel", "helper"}, set()))
            self.assertEqual(runtime.undefined_symbols(nm, combined), {"host"})

    def test_rejects_duplicate_or_missing_source_before_object_is_published(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            src = d / "kernel.c"
            src.write_text("int kernel(void) { return 1; }\n")
            out = d / "opening.o"
            cc = shlex.split(os.environ["ARM11_CC"])
            for sources in ((src, src), (d / "missing.c",)):
                with self.subTest(sources=sources), self.assertRaisesRegex(ValueError,"opening_source_inventory"):
                    opening.shader_object(cc,sources,d,out)
                self.assertFalse(out.exists())


class LocalOpeningCompositionTests(unittest.TestCase):
    def test_verified_startup_replaces_the_separate_renderer_and_initializer(self):
        from unittest.mock import patch
        from . import cuphead_private_start_methods as startup

        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp).resolve()
            data=p/"Cuphead_Data"
            (data/"Managed").mkdir(parents=True)
            for name in opening.methods.TRANSFORM_INPUTS:
                (data/"Managed"/name).write_bytes(b"private fixture")
            methods=p/"methods.jsonl"
            pending={opening.SAMPLERS,opening.LEVELS,"cup_original_boot_time_authored"}
            required=runtime.PRIVATE_INPUTS-pending

            def bind(cc,nm,core,objects,*,required,output):
                self.assertEqual(len(objects),4)
                output.write_bytes(b"private fixture relocatable")
                return required,pending,{"memcpy"}

            with patch.object(runtime,"build"), patch.object(opening,"shader_object"), \
                 patch.object(opening,"transform"), patch.object(startup,"build") as exporter, \
                 patch.object(opening.methods,"compile_renderer") as old_renderer, \
                 patch.object(opening.methods,"compile_opening_resources") as resources, \
                 patch.object(elf,"bind",side_effect=bind) as binding:
                r=opening.build(data,methods,(),p,"arm-gcc","arm-nm",include_startup_methods=True)
            old_renderer.assert_not_called()
            self.assertEqual(exporter.call_args.kwargs["methods"],methods)
            self.assertFalse(resources.call_args.kwargs["include_initializer"])
            self.assertEqual(binding.call_args.kwargs["required"],required)
            self.assertEqual(r,{"resolved":len(required),"pending":sorted(pending),
                                "system_imports":1,"original_startup_methods":True})

    def test_complete_scene_inventory_required_before_and_after_link(self):
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp).resolve()
            data=p/"Cuphead_Data"
            (data/"Managed").mkdir(parents=True)
            for name in opening.methods.TRANSFORM_INPUTS:
                (data/"Managed"/name).write_bytes(b"private fixture")
            sources=(p/"scene.c",)
            pending={opening.SAMPLERS,opening.LEVELS}
            required=runtime.PRIVATE_INPUTS-pending
            definitions=opening.SCENE_EXPORTS|{"cup_original_boot_page_meshes"}

            def bind(cc,nm,core,objects,*,required,output):
                output.write_bytes(b"private fixture relocatable")
                return required,pending,{"memcpy"}

            with patch.object(runtime,"build"), patch.object(opening,"shader_object") as data_compile, \
                 patch.object(opening,"transform"), patch.object(opening.methods,"compile_renderer"), \
                 patch.object(opening.methods,"compile_opening_resources"), \
                 patch.object(elf,"bind",side_effect=bind) as binding, \
                 patch.object(elf,"definitions") as inspect:
                for missing_before in (True,False):
                    before=set(definitions)
                    after=set(definitions)
                    (before if missing_before else after).remove("cup_boot_camera_render_source")
                    inspect.side_effect=[(before,set()),(after,set())]
                    binding.reset_mock()
                    with self.assertRaisesRegex(ValueError,"opening_scene_link_inventory"):
                        opening.build(data,p/"methods.jsonl",(),p,"arm-gcc","arm-nm",
                                      scene_sources=sources,opening_empty_meshes=True)
                    self.assertEqual(binding.call_count,0 if missing_before else 1)
                    self.assertFalse((p/opening.OUTPUT).exists())
                inspect.side_effect=[(definitions,set()),(definitions,set())]
                result=opening.build(data,p/"methods.jsonl",(),p,"arm-gcc","arm-nm",
                                     scene_sources=sources,opening_empty_meshes=True)
                self.assertEqual(data_compile.call_args.args[1],sources)
                self.assertEqual(result["compiled_scene_exports"],len(definitions))
                self.assertEqual(result["pending"],sorted(pending))
