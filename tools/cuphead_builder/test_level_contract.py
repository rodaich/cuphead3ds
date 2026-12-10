import unittest

try:
    from .cuphead_level_contract import collision_owner_summary, extract_private_veggies_bounds, prove_veggies_boot_contract, serialized_boundary_flags
except ImportError:
    from cuphead_level_contract import collision_owner_summary, extract_private_veggies_bounds, prove_veggies_boot_contract, serialized_boundary_flags


def ref(field, pid, kind, file=None):
    result = {"field": field, "path_id": pid, "target_type": kind,
              "status": "resolved_external" if file else "resolved_local"}
    if file:
        result["target_file"] = file
    return result


def node(pid, kind, refs=(), file=None, **fields):
    result = {"path_id": pid, "type": kind, "references": list(refs), "fields": fields}
    if file:
        result["file"] = file
    return result


def script(file, pid, name, assembly="Assembly-CSharp.dll"):
    return node(pid, "MonoScript", file=file, m_ClassName=name, m_Namespace="", m_AssemblyName=assembly)


class LevelContractTests(unittest.TestCase):
    def setup_graph(self):
        a, b = "sharedassets12.assets", "resources.assets"
        local = [
            node(1, "GameObject", m_IsActive=True),
            node(2, "MonoBehaviour", [
                ref("/m_GameObject", 1, "GameObject"),
                ref("/m_Script", 10, "MonoScript", a),
                ref("/LevelResources", 20, "MonoBehaviour", b)]),
        ]
        closure = {"nodes": [
            script(a, 10, "VeggiesLevel"), script(a, 21, "LevelResources"), script(a, 30, "LevelPlayerController"),
            script(a, 31, "LevelPlayerMotor"),
            node(20, "MonoBehaviour", [ref("/m_Script", 21, "MonoScript", a),
                                      ref("/levelPlayer", 30, "MonoBehaviour")], file=b),
            node(30, "MonoBehaviour", [ref("/m_Script", 30, "MonoScript", a),
                                      ref("/m_GameObject", 32, "GameObject")], file=b),
            node(32, "GameObject", [ref("/m_Component/0/component", 30, "MonoBehaviour"),
                                    ref("/m_Component/1/component", 33, "MonoBehaviour"),
                                    ref("/m_Component/2/component", 34, "BoxCollider2D"),
                                    ref("/m_Component/3/component", 35, "CircleCollider2D")], file=b),
            node(33, "MonoBehaviour", [ref("/m_Script", 31, "MonoScript", a),
                                      ref("/m_GameObject", 32, "GameObject")], file=b),
            node(34, "BoxCollider2D", [ref("/m_GameObject", 32, "GameObject")], file=b),
            node(35, "CircleCollider2D", [ref("/m_GameObject", 1, "GameObject")], file=b),
        ]}
        return local, closure

    def test_exact_boot_template_is_not_a_live_instance(self):
        out = prove_veggies_boot_contract("level12", *self.setup_graph())
        self.assertEqual(out["status"], "original_level_player_template_verified")
        self.assertEqual(out["owner_verified_collider_counts"], {"BoxCollider2D": 1})
        self.assertEqual(out["owner_verified_script_counts"], {"LevelPlayerMotor": 1})
        self.assertFalse(out["covers_runtime_instantiation"])

    def test_names_without_exact_scopes_or_reverse_edges_do_not_prove_template(self):
        local, closure = self.setup_graph()
        closure["nodes"][0]["fields"]["m_AssemblyName"] = "Other.dll"
        self.assertEqual(prove_veggies_boot_contract("level12", local, closure)["level_candidates"], 0)
        local, closure = self.setup_graph()
        closure["nodes"][6]["references"].pop(0)
        self.assertEqual(prove_veggies_boot_contract("level12", local, closure)["status"],
                         "original_player_controller_reverse_link_unverified")


    def test_mask_summary_checks_reciprocal_owner_and_does_not_claim_runtime(self):
        local, closure = self.setup_graph()
        owner = closure["nodes"][6]
        owner["fields"]["m_Layer"] = 20
        closure["nodes"][8]["fields"]["m_IsTrigger"] = False
        out = collision_owner_summary("level12", local, closure)
        self.assertEqual(out["owner_verified_layer_counts"], {20: 1})
        self.assertEqual(out["ground_mask_definition_trigger_counts"], {"nontrigger": 1})
        self.assertEqual(out["owner_or_layer_unverified"], 1)
        self.assertFalse(out["covers_runtime_instances"])


    def test_serialized_boundary_flag_is_not_runtime_activation(self):
        level = {"fields": {"bounds": {"left": 5, "right": 5, "top": 4, "bottom": 4,
                                         "leftEnabled": True, "rightEnabled": False,
                                         "topEnabled": True, "bottomEnabled": True}}}
        result = serialized_boundary_flags(level)
        self.assertEqual(result["status"], "original_serialized_bounds_verified")
        self.assertTrue(result["boot_enabled"]["bottom"])
        self.assertFalse(result["covers_runtime_activation"])
        level["fields"]["bounds"]["bottomEnabled"] = 1
        self.assertIs(serialized_boundary_flags(level)["boot_enabled"]["bottom"], True)
        level["fields"]["bounds"]["bottomEnabled"] = 2
        self.assertEqual(serialized_boundary_flags(level)["status"], "original_serialized_bounds_flags_unverified")


    def test_private_fixture_inputs_require_exact_generated_scene_script(self):
        local, closure = self.setup_graph()
        local[1].update(status="script_generated")
        local[1]["fields"]["bounds"] = {"left": 2, "right": 4, "top": 1, "bottom": 3,
                                       "leftEnabled": 0, "rightEnabled": 0,
                                       "topEnabled": 0, "bottomEnabled": 1}
        private = extract_private_veggies_bounds("level12", local, closure)
        self.assertEqual(private["extents_in_original_field_order"], [2, 4, 1, 3])
        self.assertEqual(private["boot_enabled_in_original_side_order"], [False, False, False, True])
        self.assertNotIn("extents_in_original_field_order", prove_veggies_boot_contract("level12", local, closure))
        local[1].update(status="script_header")
        self.assertIsNone(extract_private_veggies_bounds("level12", local, closure))
