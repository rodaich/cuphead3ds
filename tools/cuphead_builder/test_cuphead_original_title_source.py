"""Title validation failures never surface source data or fake activation."""
from contextlib import redirect_stdout
import io
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools.cuphead_builder import cuphead_original_title_source as title
from tools.cuphead_builder.cuphead_player_template_native import (
    PlayerTemplateNativeError, run_private_arm11,
)


class OriginalTitleSourceTests(unittest.TestCase):
    def test_one_failed_phase_is_reported_without_serialized_details(self):
        plan = {"owner_count": 34, "component_count": 88}
        original = {"structure": {}, "startup_candidates": [{"lookup": "game_type_found"}]}

        def read(_installation, *, _native=None):
            if _native is not None:
                title.verify_phase("forest_structure", refuse)
            return original

        def refuse():
            raise KeyError("sensitive serialized content")

        with TemporaryDirectory() as tmp, patch.object(title, "read_title_source", read), \
             patch.object(title, "summary", return_value=plan), redirect_stdout(io.StringIO()) as out:
            root = Path(tmp)
            destination=root/"scene.c"
            self.assertEqual(title.main([tmp,str(root/"receipt.json"),
                                         "--private-native-source",str(destination)]),1)
            self.assertFalse(destination.exists())
        self.assertIn("phase=forest_structure reason=unverified activation=false",out.getvalue())
        self.assertNotIn("sensitive",out.getvalue())

    def test_known_error_and_fixture_sentinel_are_safelisted(self):
        def exit_code(code):
            exc=PlayerTemplateNativeError("private_player_arm11_execution_failed")
            exc.fixture_exit=code
            raise exc
        for code,why in ((4,"fixture_component_identity"),(99,"private_player_arm11_execution_failed")):
            with self.subTest(code=code), self.assertRaises(title.TitleValidationError) as err:
                title.verify_phase("arm11_readback",exit_code,code)
            self.assertEqual(err.exception.detail,why)
        with self.assertRaises(title.TitleValidationError) as err:
            title.verify_phase("emit_native",title.need,False,"stage_forest_invalid_native_batch")
        self.assertEqual(err.exception.detail,"stage_forest_invalid_native_batch")

    def test_real_arm11_wrapper_retains_nonzero_fixture_exit(self):
        cc=os.getenv("ARM11_CC")
        if not cc:
            self.skipTest("set ARM11_CC to test real fixture exits")
        with self.assertRaises(title.TitleValidationError) as err:
            title.verify_phase("arm11_readback",run_private_arm11,"int main(void) { return 5; }",cc)
        self.assertEqual(err.exception.detail,"fixture_reference_readback")
