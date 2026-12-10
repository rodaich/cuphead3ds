import contextlib
import io
import json
from types import SimpleNamespace
from unittest.mock import patch
import os
from pathlib import Path
import unittest

try:
    from . import cuphead_original_scene_handoff as handoff
except ImportError:
    import cuphead_original_scene_handoff as handoff


def index(*entries):
    return {"scenes":[{"build_index":n,"scene_path":p,"serialized_level":filename}
                       for n,p,filename in entries]}


class OriginalSceneHandoffTests(unittest.TestCase):
    def test_name_not_clr_enum_is_resolved_through_ordered_settings(self):
        witness=handoff.scene_destination(index((4,"Assets/scenes/valid.unity","level4")),
                                           "valid",41,17)
        self.assertEqual((witness.build_index,witness.level_enum,witness.scene_enum),(4,41,17))
        self.assertEqual(witness.payload_file,"level4")
        self.assertNotIn("valid",repr(witness))

    def test_reject_ambiguous_and_wrong_payload_without_using_index_as_selector(self):
        for rows in (((4,"Assets/scenes/valid.unity","level5"),),
                     ((4,"Assets/scenes/VALID.unity","level4"),),
                     ((4,"Assets/scenes/valid.unity","level4"),(5,"Other/valid.unity","level5")),
                     ((4,"Assets/scenes/valid.unity",None),)):
            with self.assertRaises(handoff.SceneHandoffError):
                handoff.scene_destination(index(*rows),"valid",4,4)

    def test_no_private_information_in_filesystem_failure(self):
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(handoff.main(["private-game-path","private-audit","private-dll"]),1)
        self.assertEqual(json.loads(out.getvalue()),{"status":"original_root_pack_handoff_unverified",
                                                    "phase":"raw_input"})

    def test_safe_reason_only_and_method_ordinal(self):
        def sample(exc):
            out=io.StringIO()
            md=SimpleNamespace(close=lambda: None)
            with patch.object(handoff,"Metadata",return_value=md), \
                 patch.object(handoff,"read_methods",return_value={}), \
                 patch.object(handoff,"create_index",return_value={}), \
                 patch.object(handoff,"prove",side_effect=exc), \
                 contextlib.redirect_stdout(out):
                self.assertEqual(handoff.main(["private-game","private-audit","private-dll"]),1)
            return json.loads(out.getvalue())
        self.assertEqual(sample(handoff.SceneHandoffError("scene_handoff_method_9_body"))["reason"],
                         "scene_handoff_method_9_body")
        self.assertNotIn("reason",sample(handoff.SceneHandoffError("scene_handoff_PRIVATE")))
        self.assertNotIn("reason",sample(ValueError("private-path")))

    @unittest.skipUnless(all(os.getenv(k) for k in ("CUPHEAD_ORIGINAL_GAME_ASSEMBLY","CUPHEAD_PRIVATE_AUDIT")),
                         "needs linked original game assemblies")
    def test_actual_root_pack_clr_chain_and_build_settings_destination(self):
        dll=Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"])
        md=handoff.Metadata(dll)
        try:
            audit=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
            r=handoff.prove(md,handoff.read_methods(audit,handoff.GAME),handoff.create_index(dll.parent.parent))
        finally:
            md.close()
        self.assertEqual((r.level_enum,r.scene_enum,r.build_index),(6,13,12))

    @unittest.skipUnless(os.getenv("ARM11_CC"),"needs ARM11 compiler")
    def test_arm11_accepts_only_final_bound_site_and_exact_managed_name(self):
        route=handoff.scene_destination(index((4,"Scenes/example.unity","level4")),
                                         "example",17,99)
        handoff.arm11_witness(route,os.environ["ARM11_CC"])
