"""Controlled source inventories never report private script or object names."""
from types import SimpleNamespace as Row
import unittest

from tools.cuphead_builder import cuphead_stage_abi_coverage as coverage
from tools.cuphead_builder.cuphead_prefab_binding import PLAYER_INPUT_ABI
from tools.cuphead_builder.test_cuphead_stage_world_plan import fixture


DIGEST="1"*64
NATIVE={"GameObject":32,"Transform":40,"RectTransform":40}
PROOF=Row(assembly_sha256=DIGEST,player_input=dict(abi=PLAYER_INPUT_ABI,
          assembly="Assembly-CSharp.dll",assembly_sha256=DIGEST,engine_root_payload_prefix=0,
          object_sizes={"0x02000ac9":64},ref_types={"0x02000ac9":"PlayerInput"}),capabilities=())


class StageAbiCoverageTests(unittest.TestCase):
    def test_script_identity_and_layout_are_independent_from_payload(self):
        g=fixture()
        mono=g["objects"][-1]
        mono["references"].append({"field":"/m_Script","file_id":1,"path_id":101,
             "status":"resolved_external","target_file":"sharedassets0.assets","target_type":"MonoScript"})
        source={("sharedassets0.assets",101):("Assembly-CSharp","","PlayerInput")}
        out=coverage.inventory(g,mono_scripts=source,proof=PROOF,engine_sizes=NATIVE)
        self.assertEqual((out.covered_native_rows,out.covered_managed_rows),(8,1))
        self.assertEqual(out.managed_payload_unverified_rows,1)
        self.assertTrue(out.safe_counts()["all_wrapper_abis_verified"])
        self.assertFalse(out.safe_counts()["covers_admission"])
        source[("sharedassets0.assets",101)]=("NotTheOriginal","PrivateSpace","PlayerInput")
        out=coverage.inventory(g,mono_scripts=source,proof=PROOF,engine_sizes={"GameObject":32,"Transform":40})
        self.assertEqual(out.missing_native,(("RectTransform",1),))
        self.assertEqual(out.missing_managed,((("NotTheOriginal","PrivateSpace","PlayerInput"),1),))
        self.assertEqual(out.safe_counts()["missing_managed_rows"],1)
        self.assertNotIn("PrivateSpace",repr(out))
        self.assertNotIn("PlayerInput",repr(out.safe_counts()))

    def test_missing_pointer_and_external_file_namespace_do_not_infer_script(self):
        g=fixture()
        mono=g["objects"][-1]
        mono["references"].append({"field":"/m_Script","file_id":1,"path_id":101,
             "status":"resolved_external","target_file":"level12","target_type":"MonoScript"})
        out=coverage.inventory(g,mono_scripts={("level12",101):("Assembly-CSharp","","PlayerInput")},
                               proof=PROOF,engine_sizes=NATIVE)
        self.assertEqual(out.script_identity_unverified_rows,1)
        self.assertFalse(out.safe_counts()["all_wrapper_abis_verified"])
        self.assertEqual(out.missing_managed,())
