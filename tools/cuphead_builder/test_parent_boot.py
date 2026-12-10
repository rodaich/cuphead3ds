import unittest

try:
    from .cuphead_parent_boot import ParentBootError, plan_parents
except ImportError:
    from cuphead_parent_boot import ParentBootError, plan_parents


def reference(pid, t, state="resolved_local"):
    return {"path_id": pid, "target_type": t, "status": state}


def scene():
    transforms = [
        {"path_id": 80, "type": "Transform", "status": "decoded", "hierarchy": {
            "parent": reference(91, "Transform"), "game_object": reference(14, "GameObject"), "children": []}},
        {"path_id": 91, "type": "Transform", "status": "decoded", "hierarchy": {
            "parent": reference(0, None, "null"), "game_object": reference(27, "GameObject"),
            "children": [reference(80, "Transform")]}},
    ]
    return transforms + [
        {"path_id": 14, "type": "GameObject", "components": [reference(80, "Transform")]},
        {"path_id": 27, "type": "GameObject", "components": [reference(91, "Transform")]},
    ]


class ParentBootTests(unittest.TestCase):
    def test_parent_first_exact_identity(self):
        rows = plan_parents(scene())
        self.assertEqual(rows, [{"transform_path_id": 91, "owner_path_id": 27, "parent_index": None},
                                {"transform_path_id": 80, "owner_path_id": 14, "parent_index": 0}])

    def test_unresolved_parent_not_a_null_root(self):
        nodes = scene()
        nodes[0]["hierarchy"]["parent"]["status"] = "unresolved_external"
        with self.assertRaisesRegex(ParentBootError, "unverified_transform_parent"):
            plan_parents(nodes)

    def test_nonreciprocal_child_and_cycle_fail(self):
        nodes = scene()
        nodes[1]["hierarchy"]["children"] = []
        with self.assertRaisesRegex(ParentBootError, "nonreciprocal_transform_parent"):
            plan_parents(nodes)
        nodes = scene()
        nodes[1]["hierarchy"]["parent"] = reference(80, "Transform")
        nodes[0]["hierarchy"]["children"] = [reference(91, "Transform")]
        with self.assertRaisesRegex(ParentBootError, "transform_cycle"):
            plan_parents(nodes)
