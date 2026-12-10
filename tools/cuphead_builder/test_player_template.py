"""Synthetic graph fixture: exact namespaces/order, no original assets."""
import unittest

try:
    from .cuphead_player_template import plan_private_player_template, PlayerTemplateError, ROLES, SCENE
except ImportError:
    from cuphead_player_template import plan_private_player_template, PlayerTemplateError, ROLES, SCENE


def ref(field, pid, kind=None, file=None, file_id=None):
    return {"field": field, "path_id": pid,
            "file_id": (1 if file else 0) if file_id is None else file_id,
            "target_type": kind, "target_file": file,
            "status": ("null" if pid == 0 else "resolved_external" if file else "resolved_local")}


def node(pid, kind, refs=(), file=None, **fields):
    return {"file": file, "path_id": pid, "type": kind, "references": list(refs),
            "fields": fields, "status": "decoded"}


def fixture():
    a, b = "sharedassets12.assets", "resources.assets"
    script_nodes = [node(i, "MonoScript", file=a, m_ClassName=name, m_Namespace="",
                         m_AssemblyName="Assembly-CSharp.dll")
                    for i, name in enumerate(("VeggiesLevel", "LevelResources", *sorted(ROLES)), 1)]
    components = [node(i, "MonoBehaviour",
                       [ref("/m_GameObject", 20, "GameObject"), ref("/m_Script", i-27, "MonoScript", a)],
                       file=b, m_Enabled=(i % 2))
                  for i in range(30, 30+len(ROLES))]
    role = dict(zip(sorted(ROLES), components))
    controller = role["LevelPlayerController"]
    p = {"m_LocalPosition": dict(x=-0.0, y=0.0, z=0.0),
         "m_LocalRotation": dict(x=0.0, y=0.0, z=0.0, w=1.0),
         "m_LocalScale": dict(x=1.0, y=1.0, z=1.0)}
    controller["references"] += [ref("/child", 23, "Transform"),
                                 ref("/asset", 23, "Texture2D", a), ref("/explicit", 0)]
    game = node(20, "GameObject",
                [ref(f"/m_Component/{i}/component", c["path_id"], c["type"])
                 for i,c in enumerate([node(21,"Transform"),*components,node(22,"BoxCollider2D")])][::-1],
                file=b, m_IsActive=True, m_Layer=7, m_Tag=3)  # Compare explicit ordinal, not source list order.
    addr = [
        node(19, "MonoBehaviour", [ref("/m_Script", 2, "MonoScript", a),
                                   ref("/levelPlayer", controller["path_id"], "MonoBehaviour")], file=b),
        game,
        node(21, "Transform", [ref("/m_GameObject",20,"GameObject"),ref("/m_Father",0),
                                 ref("/m_Children/0",23,"Transform")],file=b,**p),
        node(22,"BoxCollider2D",[ref("/m_GameObject",20,"GameObject")],file=b,m_Enabled=True),
        node(23,"Transform",[ref("/m_GameObject",24,"GameObject"),ref("/m_Father",21,"Transform")],file=b,**p),
        node(24,"GameObject",[ref("/m_Component/0/component",23,"Transform")],file=b,m_IsActive=False,m_Layer=31),
        node(23,"Texture2D",file=a), # same path id as child but namespace differs
        *components, *script_nodes,
    ]
    return {"scene":{"build_index":12,"scene_path":SCENE},"serialized_file":"level12",
            "objects":[node(1,"MonoBehaviour",[ref("/m_Script",1,"MonoScript",a),
                                             ref("/LevelResources",19,"MonoBehaviour",b)])],
            "external_closure":{"nodes":addr}}, game, controller


class PlayerTemplateTests(unittest.TestCase):
    def test_exact_children_order_scope_and_bits(self):
        g, _, ctrl = fixture()
        result = plan_private_player_template(g)
        self.assertEqual(result["status"], "verified_original_player_template_structure")
        root, child = result["owners"]
        self.assertEqual(child["parent_transform"], root["transform"])
        self.assertEqual([root["active_self"],child["active_self"]], [1,0])
        self.assertEqual([root["layer"],child["layer"]], [7,31])
        self.assertEqual(root["raw_tag_slot"],3)
        self.assertIsNone(child["raw_tag_slot"])
        self.assertEqual(root["components"][0]["identity"], root["transform"])
        self.assertEqual(root["local_pose_words"]["m_LocalPosition"][0], 0x80000000)
        row = next(x for x in result["pointers"] if x["source"][1] == ctrl["path_id"])
        ptrs = {r["field"]:r for r in row["references"]}
        self.assertEqual(ptrs["/child"]["classification"], "internal_template")
        self.assertEqual(ptrs["/asset"]["classification"], "indexed_non_template")
        self.assertEqual(ptrs["/explicit"]["classification"], "explicit_null")
        self.assertFalse(result["covers_runtime_instantiation"])
        self.assertFalse(result["covers_reference_materialization"])

    def test_missing_pointers_never_treated_as_explicit_null_or_shared(self):
        g, _, ctrl = fixture()
        ctrl["references"] += [ref("/unknown", 99, "Texture2D"),
                               ref("/bad_file_id", 23, "Transform", file_id=2),
                               ref("/bad_type", 23, "Texture2D")]
        result = plan_private_player_template(g)
        row = next(x for x in result["pointers"] if x["source"][1] == ctrl["path_id"])
        ptrs = {r["field"]:r for r in row["references"]}
        self.assertEqual(ptrs["/unknown"]["classification"], "declared_not_walked")
        self.assertEqual(ptrs["/bad_file_id"]["classification"], "unverified")
        self.assertEqual(ptrs["/bad_type"]["classification"], "unverified")

    def test_component_slot_or_backlink_disallows_template(self):
        g, game, _ = fixture()
        game["references"].append(game["references"][0])
        with self.assertRaisesRegex(PlayerTemplateError, "duplicate_order_slot"):
            plan_private_player_template(g)
        g,_,ctrl = fixture()
        c = next(n for n in g["external_closure"]["nodes"]
                 if n["type"] == "MonoBehaviour" and n is not ctrl and n["path_id"] >= 30)
        c["references"][0] = ref("/m_GameObject",24,"GameObject")
        with self.assertRaisesRegex(PlayerTemplateError, "component_owner_mismatch"):
            plan_private_player_template(g)

    def test_noncanonical_parent_null_and_missing_frontier(self):
        g, _, _ = fixture()
        g["external_closure"]["nodes"][2]["references"][1]["file_id"] = 1
        with self.assertRaisesRegex(PlayerTemplateError, "noncanonical_null"):
            plan_private_player_template(g)
        g, _, _ = fixture()
        g["external_closure"]["nodes"].pop(3)
        with self.assertRaisesRegex(PlayerTemplateError, "target_not_in_graph_frontier"):
            plan_private_player_template(g)

    def test_missing_and_wrong_assembly_roles_fail(self):
        g, _, _ = fixture()
        scripts = [n for n in g["external_closure"]["nodes"]
                   if n["fields"].get("m_ClassName")=="LevelPlayerMotor"]
        scripts[0]["fields"]["m_AssemblyName"] = "Other"
        with self.assertRaisesRegex(PlayerTemplateError, "required_root_role_unverified"):
            plan_private_player_template(g)

    def test_ancestry_and_activity(self):
        g, _, _ = fixture()
        g["external_closure"]["nodes"][4]["references"][1] = ref("/m_Father",0)
        with self.assertRaisesRegex(PlayerTemplateError, "parent_mismatch"):
            plan_private_player_template(g)
        g, game, _ = fixture()
        game["fields"]["m_IsActive"] = 2
        with self.assertRaisesRegex(PlayerTemplateError, "unverified_activity"):
            plan_private_player_template(g)


    def test_lazy_loads_only_required_structure(self):
        g, _, _ = fixture()
        selected = next(n for n in g["external_closure"]["nodes"]
                        if n["file"] == "resources.assets" and n["path_id"] == 22)
        g["external_closure"]["nodes"].remove(selected)
        seen = []

        def lazy(file, pid, kind):
            seen.append((file, pid, kind))
            return selected

        plan = plan_private_player_template(g, lazy)
        self.assertEqual(plan["status"], "verified_original_player_template_structure")
        self.assertEqual(seen, [("resources.assets", 22, "BoxCollider2D")])
        with self.assertRaisesRegex(PlayerTemplateError,"lazy_identity_mismatch"):
            plan_private_player_template(g, lambda *_: dict(selected,path_id=99))

if __name__ == "__main__":
    unittest.main()
