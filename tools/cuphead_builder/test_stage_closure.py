import unittest
try:
    from .cuphead_stage_closure import expand_stage_closure
except ImportError:
    from cuphead_stage_closure import expand_stage_closure


def external(file, pid, kind):
    return {"status": "resolved_external", "target_file": file, "target_type": kind, "path_id": pid}


def local(pid, kind):
    return {"status": "resolved_local", "target_type": kind, "path_id": pid}


class StageClosureTests(unittest.TestCase):
    def setUp(self):
        self.a = "sharedassets12.assets"
        self.b = "resources.assets"
        self.seed = external(self.a, 1, "Sprite")
        self.graph = {
            (self.a, 1): {"type": "Sprite", "status": "decoded",
                          "references": [local(2, "Material"), external(self.b, 1, "Sprite")]},
            (self.a, 2): {"type": "Material", "status": "decoded", "references": [self.seed]},
            (self.b, 1): {"type": "Sprite", "status": "decoded", "references": [local(1, "Sprite")]},
        }

    def load(self, file, pid):
        return self.graph[file, pid]

    def test_cycles_and_distinct_serialized_namespaces(self):
        out = expand_stage_closure([self.seed, self.seed], self.load)
        self.assertTrue(out["complete"])
        self.assertEqual([(n["file"], n["path_id"]) for n in out["nodes"]],
                         [(self.a, 1), (self.a, 2), (self.b, 1)])

    def test_caps_report_incomplete(self):
        self.assertIn("node_budget", expand_stage_closure([self.seed], self.load, max_nodes=2)["issue_counts"])
        out = expand_stage_closure([self.seed], self.load, max_edges=1)
        self.assertTrue(out["truncated"])
        self.assertFalse(out["complete"])

    def test_unknown_references_and_partial_headers_fail_closed(self):
        self.graph[self.b, 1]["status"] = "script_header"
        self.graph[self.b, 1]["references"].append(
            {"status": "unresolved_external", "reason": "unsupported_external_path"})
        out = expand_stage_closure([self.seed, external(self.a, 1, "Material"),
                                    external("../outside.assets", 1, "Sprite")], self.load)
        self.assertFalse(out["complete"])
        for issue in ("script_header", "unsupported_external_path", "conflicting_target_type",
                      "invalid_target_identity"):
            self.assertIn(issue, out["issue_counts"])

    def test_scoped_physics_paths_exclude_media_without_claiming_full_closure(self):
        root = external(self.a, 10, "GameObject")
        box = local(11, "BoxCollider2D")
        self.graph[self.a, 10] = {"type": "GameObject", "status": "decoded",
                                   "references": [self.seed, box], "fields": {"m_Layer": 7}}
        self.graph[self.a, 11] = {"type": "BoxCollider2D", "status": "decoded",
                                   "references": [local(10, "GameObject")],
                                   "fields": {"m_Size": {"x": 2, "y": 1}}}
        out = expand_stage_closure([root], self.load, max_nodes=2,
                                   include_target={"GameObject", "BoxCollider2D"}.__contains__)
        self.assertTrue(out["selected_frontier_complete"])
        self.assertFalse(out["complete"])
        self.assertEqual(out["excluded_reference_types"], {"Sprite": 1})
        self.assertEqual(out["nodes"][1]["fields"]["m_Size"], {"x": 2, "y": 1})

    def test_scoped_physics_paths_preserve_unresolved_identity(self):
        self.graph[self.a, 1]["references"] = [{"status": "unresolved_external",
                                                 "reason": "unverified_external_guid_or_type"}]
        out = expand_stage_closure([self.seed], self.load, include_target=lambda _kind: True)
        self.assertFalse(out["selected_frontier_complete"])
        self.assertEqual(out["issue_counts"], {"unverified_external_guid_or_type": 1})
