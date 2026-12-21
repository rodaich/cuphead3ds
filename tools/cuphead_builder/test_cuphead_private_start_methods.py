from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools.cuphead_builder import cuphead_private_start_methods as start
from tools.cuphead_builder.cuphead_prepare_local_title import SETTINGS_IO_MODULES


class OriginalStartMethodsTests(unittest.TestCase):
    def test_inspects_only_a_verified_startup_slice_not_a_provider_or_executable(self):
        obj=Path("original-start-methods.o")
        for defs,weak,allowed in ((start.REQUIRED,set(),True),
                                   (start.REQUIRED-{"cup_aot_06000d9b"},set(),False),
                                   (start.REQUIRED,{"cup_boot_start_pipeline_bind_original"},False),
                                   (start.REQUIRED|{"main"},set(),False),
                                   (start.REQUIRED|{"cup_original_startup_provider_prepare"},set(),False)):
            with self.subTest(allowed=allowed), patch.object(start.elf,"arm_object") as arm, \
                 patch.object(start.elf,"definitions",return_value=(defs,weak)), \
                 patch.object(start.core,"undefined_symbols",return_value={"cup_rt_generation"}):
                if allowed:
                    self.assertEqual(start.inspect(obj,["nm"]),(len(start.REQUIRED),1))
                else:
                    with self.assertRaisesRegex(ValueError,"startup_managed_slice_incomplete"):
                        start.inspect(obj,["nm"])
                arm.assert_called_once_with(obj)

    def test_requires_the_arm11_proof_before_compiling_or_publishing(self):
        with TemporaryDirectory() as work:
            root=Path(work).resolve()
            data=root/"game"/"Cuphead_Data"
            managed=data/"Managed"
            managed.mkdir(parents=True)
            for name in (start.GAME,start.CORLIB):
                (managed/name).touch()
            for name in SETTINGS_IO_MODULES:
                (managed/name).write_bytes(b"fixture")
            (data/"globalgamemanagers").touch()
            output=root/"start.o"

            def fake_scan(managed,name,directory):
                directory.mkdir()
                path=directory/"audit"
                path.write_bytes(b"fixture\n")
                return path

            def fake_prefab(args):
                Path(args[args.index("--private-output")+1]).write_text("{}")
                return 0

            with patch.object(start,"scan",side_effect=fake_scan), \
                 patch.object(start.scene,"plan",return_value={}), \
                 patch.object(start.prefab,"main",side_effect=fake_prefab), \
                 patch.object(start.awake,"probe",side_effect=ValueError("startup_managed_slice_pipeline")) as probe, \
                 patch.object(start.aot,"compile_object") as compile_obj:
                with self.assertRaisesRegex(ValueError,"startup_managed_slice_pipeline"):
                    start.build(data,output,"cc","nm")
                self.assertTrue(probe.call_args.kwargs["require_start_pipeline"])
                self.assertEqual(probe.call_args.kwargs["structure_compiler"],"cc")
                compile_obj.assert_not_called()
                self.assertFalse(output.exists())


if __name__=="__main__":
    unittest.main()
