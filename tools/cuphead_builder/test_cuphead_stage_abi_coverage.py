"""Controlled source inventories never report private script or object names."""
from contextlib import ExitStack, redirect_stdout
import io
from pathlib import Path
import tempfile
from unittest.mock import patch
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


    def test_unexpected_metadata_diagnostic_never_includes_values_or_paths(self):
        try:
            raise TypeError("private asset token or link value")
        except TypeError as exc:
            self.assertEqual(coverage.safe_storage_failure(exc),
                             ("invalid_metadata_shape","unclassified_source"))

    def test_cli_emits_private_structure_only_with_complete_wrapper_abis(self):
        g=fixture()
        mono=g["objects"][-1]
        mono["references"].append({"field":"/m_Script","file_id":1,"path_id":101,
             "status":"resolved_external","target_file":"sharedassets0.assets","target_type":"MonoScript"})

        def graph(installation,scene,*,generate_script_fields,private_scene_scripts):
            self.assertEqual(scene,"12")
            self.assertTrue(generate_script_fields)
            private_scene_scripts[("sharedassets0.assets",101)]=("Assembly-CSharp","","PlayerInput")
            return g

        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            data=Path(tmp);(data/"Managed").mkdir()
            out=data/"private.c"
            stack.enter_context(patch.object(coverage,"data_directory",return_value=data))
            stack.enter_context(patch.object(coverage,"source_digest",return_value=DIGEST))
            stack.enter_context(patch.object(coverage.registry,"compose_player_registry",return_value=PROOF))
            stack.enter_context(patch.object(coverage,"authenticate_scene_extensions",return_value=PROOF))
            stack.enter_context(patch.object(coverage,"stage_graph",side_effect=graph))
            stack.enter_context(patch("tools.cuphead_builder.cuphead_stage_managed_storage.prove_observed_stage_storage",
                                      return_value=Row(layouts=(),capabilities=(),safe_counts=lambda: {})))
            probe=stack.enter_context(patch.object(coverage,"probe_native_prefab_engine_sizes",
                                                  return_value={"GameObject":32,"Transform":40}))
            log=stack.enter_context(redirect_stdout(io.StringIO()))
            args=[tmp,"--private-structure-c",str(out)]
            self.assertEqual(coverage.main(args),1)
            self.assertFalse(out.exists())
            self.assertIn("private_structure_requires_complete_wrapper_abis",log.getvalue())
            probe.return_value=NATIVE
            self.assertEqual(coverage.main(args),0)
            content=out.read_bytes()
            self.assertIn(b"cup_root_pack_materialize_structure",content)
            self.assertNotIn(b"PlayerInput",content)
