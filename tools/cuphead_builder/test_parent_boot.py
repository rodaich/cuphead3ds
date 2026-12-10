import os
import unittest

try:
    from .cuphead_parent_native import check_parent_boot
    from .cuphead_parent_boot import ParentBootError, plan_active_self, plan_parents
except ImportError:
    from cuphead_parent_native import check_parent_boot
    from cuphead_parent_boot import ParentBootError, plan_active_self, plan_parents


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


    def test_activity_uses_decoded_owner_and_exact_boolean(self):
        nodes = scene()
        rows = plan_parents(nodes)
        nodes[2].update(status="decoded", fields={"m_IsActive": True})
        nodes[3].update(status="decoded", fields={"m_IsActive": 0})
        self.assertEqual(plan_active_self(rows, nodes), [0, 1])
        for invalid in (None, -1, 2, "0", 0.0):
            nodes[3]["fields"]["m_IsActive"] = invalid
            with self.assertRaisesRegex(ParentBootError, "unverified_original_gameobject_active_self"):
                plan_active_self(rows, nodes)

    def test_active_self_and_hierarchy_on_arm11(self):
        cc = os.getenv("ARM11_CC")
        if not cc:
            self.skipTest("set ARM11_CC")
        self.assertEqual(check_parent_boot(plan_parents(scene()), cc, [0, 1]),
                         {"verified_native_parent_rows": 2, "verified_native_plain_transforms": 2,
                          "verified_native_activity_rows": 2,
                          "covers_runtime_instantiation": False, "covers_setactive_lifecycle": False})
