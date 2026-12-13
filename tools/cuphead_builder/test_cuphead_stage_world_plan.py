import copy
import unittest

from tools.cuphead_builder.cuphead_stage_graph import graph_relations, pptrs, resolve_reference, RELEASE_ROOT_ORDER_ABSENT
from tools.cuphead_builder.cuphead_stage_world_plan import build_plan, summary, WorldPlanError


def fixture():
    def ptr(i):
        return {"m_FileID": 0, "m_PathID": i}

    def go(ids, active=True):
        # Deliberately use the serialized array slot order, not IDs.
        return {"m_Component": [{"component": ptr(i)} for i in ids],
                "m_Name": "private synthetic name", "m_IsActive": active, "m_Tag": 0, "m_Layer": 7}

    def transform(owner, parent, children, order):
        return {"m_GameObject": ptr(owner), "m_Father": ptr(parent),
                "m_Children": [ptr(i) for i in children], "m_RootOrder": order,
                "m_LocalPosition": {"x": -0.0, "y": 0.5, "z": 0.0},
                "m_LocalRotation": {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0},
                "m_LocalScale": {"x": 1.0, "y": 1.0, "z": 1.0}}
    objects = [
        (20, "GameObject", go([61, 1]), "decoded"),
        (21, "GameObject", go([62], False), "decoded"),
        (22, "GameObject", go([63]), "decoded"),
        (23, "GameObject", go([64]), "decoded"),
        (61, "Transform", transform(20, 0, [63, 62], 1), "decoded"),
        (62, "Transform", transform(21, 61, [], 1), "decoded"),
        (63, "RectTransform", transform(22, 61, [], 0), "decoded"),
        (64, "Transform", transform(23, 0, [], 0), "decoded"),
        (1, "MonoBehaviour", {"m_GameObject": ptr(20)}, "script_header"),
    ]
    kinds = {pid: kind for pid, kind, _, _ in objects}
    rows = [{"path_id": pid, "type": kind, "status": status, "fields": data, "references": [
        resolve_reference(field, fid, cid, kinds, []) for field, fid, cid in pptrs(data)
    ]} for pid, kind, data, status in objects]
    roots, issues = graph_relations(rows)
    return {"schema": 1, "scene": {"build_index": 12, "scene_path": "Assets/scene_level_veggies.unity",
        "serialized_level": "level12"}, "serialized_file": "level12", "objects": rows,
        "graph_issues": issues, "transform_roots": roots}


class StageWorldPlanTests(unittest.TestCase):
    def test_title_destination_is_not_a_boot_or_root_pack_alias(self):
        graph=fixture()
        graph["scene"]={"build_index":1,"scene_path":"Assets/scene_title.unity","serialized_level":"level1"}
        graph["serialized_file"]="level1"
        out=build_plan(graph,title=True)
        self.assertEqual((out["build_index"],out["serialized_file"]),(1,"level1"))
        self.assertFalse(out["covers_native_instantiation"])
        self.assertFalse(out["covers_unity_query_order"])
        for kwargs in ({},{"boot":True},{"boot":True,"title":True}):
            with self.assertRaisesRegex(WorldPlanError,"stage_world_wrong_original_destination"):
                build_plan(graph,**kwargs)
        graph["scene"]["scene_path"]="Assets/scene_level_veggies.unity"
        with self.assertRaisesRegex(WorldPlanError,"stage_world_wrong_original_destination"):
            build_plan(graph,title=True)

    def test_private_scene_deterministic_and_preserves_order_and_bits(self):
        graph = fixture()
        plan = build_plan(graph)
        from_reverse = copy.deepcopy(graph)
        from_reverse["objects"].reverse()
        for node in from_reverse["objects"]:
            node["references"].reverse()
        self.assertEqual(build_plan(from_reverse), plan)
        roots = plan["roots"]
        self.assertEqual([r["root"] for r in roots], [61, 64])
        owners = roots[0]["owners"]
        self.assertEqual([o["transform"] for o in owners], [61, 63, 62])
        self.assertEqual([c["path_id"] for c in owners[0]["components"]], [61, 1])
        self.assertEqual(owners[0]["position_words"], [0x80000000, 0x3f000000, 0])
        self.assertFalse(owners[-1]["active_self"])
        self.assertEqual(owners[1]["transform_type"], "RectTransform")
        counts = summary(plan)
        self.assertEqual(counts["component_source_status"], {"decoded": 4, "script_header": 1})
        self.assertFalse(counts["covers_unity_query_order"])
        self.assertNotIn("private synthetic name", repr(counts))

    def test_release_format_does_not_invent_root_sibling_ordinals(self):
        graph=fixture()
        for row in graph["objects"]:
            if row["type"] in ("Transform","RectTransform"):
                del row["fields"]["m_RootOrder"]
                row["root_order_storage"]=RELEASE_ROOT_ORDER_ABSENT
        plan=build_plan(graph)
        self.assertEqual(summary(plan)["roots_missing_serialized_ordinal"],2)
        self.assertFalse(plan["covers_root_sibling_order"])
        self.assertIsNone(plan["roots"][0]["owners"][0]["root_order"])
        self.assertEqual([r["transform"] for r in plan["roots"][0]["owners"]],[61,63,62])
        graph["objects"][4].pop("root_order_storage")
        with self.assertRaisesRegex(WorldPlanError,"authored_root_order_missing"):
            build_plan(graph)

    def test_rejects_unknown_source_and_ambiguous_slots_and_unlisted_objects(self):
        graph = fixture()
        for mutant, msg in (
            (lambda g: g["scene"].update(build_index=8), "wrong_original_destination"),
            (lambda g: g["objects"][0]["references"][1].update(field="/m_Component/2/component"), "noncontiguous"),
            (lambda g: g["objects"][0]["references"][1].update(file_id=1), "nonlocal"),
            (lambda g: g["objects"][0]["references"].pop(), "unlisted_component"),
            (lambda g: g["objects"][4]["fields"]["m_LocalPosition"].update(x=1.1), "not_binary32"),
            (lambda g: g["transform_roots"].pop(), "unverified_root_set"),
        ):
            with self.subTest(msg=msg):
                altered = copy.deepcopy(graph)
                mutant(altered)
                with self.assertRaisesRegex(WorldPlanError, msg):
                    build_plan(altered)
