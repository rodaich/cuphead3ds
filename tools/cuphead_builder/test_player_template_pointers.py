"""Test only synthetic private plan and count output."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

try:
    from .cuphead_player_template_pointers import (ASSEMBLY, _FIELDS, PlayerPointerError,
                                                   compiler_fields, plan_private_player_pointer_slots,
                                                   scoped_pointer_counts)
    from .cuphead_player_template import plan_private_player_template
    from .test_player_template import fixture
except ImportError:
    from cuphead_player_template_pointers import (ASSEMBLY, _FIELDS, PlayerPointerError,
                                                  compiler_fields, plan_private_player_pointer_slots,
                                                  scoped_pointer_counts)
    from cuphead_player_template import plan_private_player_template
    from test_player_template import fixture

SHA = "d"*64


def inputs():
    plan = plan_private_player_template(fixture()[0])
    comp = next(c for c in plan["owners"][0]["components"]
                if c["script"] and c["script"][2] == "LevelPlayerAnimationController")
    source = next(r for r in plan["pointers"] if r["source"] == comp["identity"])
    source["references"] += [
        {"field":"/runDustRoot", "classification":"internal_template",
         "target":plan["owners"][1]["transform"]},
        {"field":"/sparkleRoot", "classification":"explicit_null",
         "target":None, "source_file_id":0, "source_path_id":0},
    ]
    audit = {"assemblies":[{"file":ASSEMBLY,"sha256":SHA}],"classes":[]}
    for role,(token, fields) in _FIELDS.items():
        audit["classes"].append({"assembly":ASSEMBLY,"full_name":role,"namespace":"",
                                 "metadata_token":token,"field_metadata":[
                                     {"metadata_token":rid,"name":name,"signature_hex":"06120d"}
                                     for name,rid in fields.items()]})
    layout = {"assembly":ASSEMBLY,"assembly_sha256":SHA,
              "external_types":{"0x01000003":"UnityEngine.Transform"},
              "object_sizes":{"0x02000a11":32},"fields":{
                  "0x0400443b":{"owner_token":"0x02000a11","symbol":"LevelPlayerAnimationController::runDustRoot",
                                "signature_hex":"06120d","object_size":32,"offset":16},
                  "0x0400443c":{"owner_token":"0x02000a11","symbol":"LevelPlayerAnimationController::sparkleRoot",
                                "signature_hex":"06120d","object_size":32,"offset":20}}}
    return plan,audit,layout,source


class PlayerPointerTests(unittest.TestCase):
    def test_count_only_reports_roundtrip_and_verifies_install_fingerprint(self):
        plan,audit,_,_=inputs()
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            template, metadata, dll=(d/n for n in ("template.json","types.json","game.dll"))
            template.write_text(json.dumps({"schema":1,"plan":plan}),encoding="utf-8")
            dll.write_bytes(b"synthetic raw assembly")
            audit["assemblies"][0]["sha256"]=hashlib.sha256(dll.read_bytes()).hexdigest()
            metadata.write_text(json.dumps(audit),encoding="utf-8")
            summary=scoped_pointer_counts(template,metadata,dll)
            self.assertEqual(summary["verified_target_counts"],{"internal":1,"null":1})
            self.assertEqual(summary["blocked_counts"],{"missing_verified_serialized_field":4})
            self.assertNotIn("private_bindings",summary)
            dll.write_bytes(b"modified")
            with self.assertRaisesRegex(PlayerPointerError,"player_pointers_original_assembly_mismatch"):
                scoped_pointer_counts(template,metadata,dll)

    def test_symbolic_then_supplied_layout(self):
        plan,audit,layout,_ = inputs()
        a = plan_private_player_pointer_slots(plan,audit,SHA)
        self.assertEqual(a["bindings_with_supplied_layout"],0)
        self.assertEqual(a["blocked_counts"],{"missing_verified_serialized_field":4})
        self.assertEqual([x["target_kind"] for x in a["private_bindings"]],["internal","null"])
        self.assertEqual(a["private_bindings"][0]["template_target"],plan["owners"][1]["transform"])
        b = plan_private_player_pointer_slots(plan,audit,SHA,layout=layout)
        self.assertEqual(b["bindings_with_supplied_layout"],2)
        self.assertEqual([x["slot"] for x in b["private_bindings"]],[(16,32),(20,32)])
        self.assertFalse(b["covers_reference_materialization"])
        self.assertFalse(b["covers_runtime_instantiation"])

    def test_wrong_hash_or_type_rejected(self):
        _,audit,_,_ = inputs()
        with self.assertRaisesRegex(PlayerPointerError,"assembly_mismatch"):
            compiler_fields(audit,"e"*64)
        audit["classes"][0]["field_metadata"][0]["signature_hex"]="0608"
        with self.assertRaisesRegex(PlayerPointerError,"field_unproven"):
            compiler_fields(audit,SHA)

    def test_wrong_type_targets_and_noncanonical_null_block(self):
        plan,audit,_,source = inputs()
        source["references"][-2]["target"] = plan["source_controller"]
        source["references"][-1]["source_file_id"] = 1
        result = plan_private_player_pointer_slots(plan,audit,SHA)
        self.assertEqual(result["private_bindings"],[])
        self.assertEqual(result["blocked_counts"]["unverified_or_non_template_target"],2)

    def test_layout_cross_scope_duplicate_or_unaligned_rejected(self):
        plan,audit,layout,_ = inputs()
        layout["fields"]["0x0400443b"]["offset"] = 3
        with self.assertRaisesRegex(PlayerPointerError,"invalid_layout_slot"):
            plan_private_player_pointer_slots(plan,audit,SHA,layout=layout)
        layout["fields"]["0x0400443b"]["offset"] = 20
        with self.assertRaisesRegex(PlayerPointerError,"overlapping_slots"):
            plan_private_player_pointer_slots(plan,audit,SHA,layout=layout)
        layout["external_types"] = {"0x01000003":"UnityEngine.GameObject"}
        with self.assertRaisesRegex(PlayerPointerError,"layout_provenance"):
            plan_private_player_pointer_slots(plan,audit,SHA,layout=layout)


if __name__ == "__main__":
    unittest.main()
