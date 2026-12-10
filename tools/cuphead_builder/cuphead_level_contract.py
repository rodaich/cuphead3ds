"""Prove the Veggies stage's original serialized LevelResources player reference."""
from collections import Counter

GAME_ASSEMBLY = {"Assembly-CSharp", "Assembly-CSharp.dll"}
COLLIDERS = {"BoxCollider2D", "CircleCollider2D", "CapsuleCollider2D", "EdgeCollider2D",
             "PolygonCollider2D", "CompositeCollider2D", "TilemapCollider2D"}


def reference_target(source, field, index):
    candidates = [r for r in source["references"] if r["field"] == field]
    if len(candidates) != 1:
        return None
    ref = candidates[0]
    if ref["status"] == "resolved_local":
        file = source["file"]
    elif ref["status"] == "resolved_external":
        file = ref["target_file"]
    else:
        return None
    node = index.get((file, ref["path_id"]))
    return node if node is not None and node["type"] == ref.get("target_type") else None


def assembly_class(node, index):
    if node["type"] != "MonoBehaviour":
        return None
    script = reference_target(node, "/m_Script", index)
    if not script or script["type"] != "MonoScript":
        return None
    fields = script.get("fields", {})
    if fields.get("m_AssemblyName") not in GAME_ASSEMBLY or fields.get("m_Namespace") != "":
        return None
    return fields.get("m_ClassName")


def serialized_boundary_flags(level):
    data = level.get("fields", {}).get("bounds")
    edges = ("left", "right", "top", "bottom")
    flags = ("leftEnabled", "rightEnabled", "topEnabled", "bottomEnabled")
    if not isinstance(data, dict) or any(type(data.get(k)) is not int
                                        or not -(2**31) < data[k] < 2**31 for k in edges):
        return {"status": "original_serialized_bounds_unverified"}
    # These exact four original managed fields have CLR signature 06 02
    # (Boolean). Unity type trees can represent serialized bool as UInt8.
    # Accept its 0/1 representation, never an arbitrary nonzero byte.
    if any(type(data.get(k)) not in (bool, int) or data[k] not in (0, 1) for k in flags):
        return {"status": "original_serialized_bounds_flags_unverified",
                "absent_flag_count": sum(k not in data for k in flags),
                "unsupported_flag_count": sum(k in data and
                    (type(data[k]) not in (bool, int) or data[k] not in (0, 1)) for k in flags)}
    # Bounds.SetColliderPositions applies negation to the left and bottom
    # extents before passing xMin/yMin to the original Unity Rect setters.
    if -data["left"] >= data["right"] or -data["bottom"] >= data["top"]:
        return {"status": "invalid_original_serialized_bounds_extents"}
    # The original SetupCollider uses the bottomEnabled flag to activate
    # the generated Level_Ground. No per-tick runtime activation is inferred.
    return {"status": "original_serialized_bounds_verified",
            "boot_enabled": {name: bool(data[name + "Enabled"]) for name in edges},
            "covers_runtime_activation": False}


def extract_private_veggies_bounds(serialized_file, local_nodes, closure):
    """Local fixture inputs from exact original scene, never part of CI summaries."""
    if not isinstance(closure, dict):
        return None
    index = {}
    for node in [*({**n, "file": serialized_file} for n in local_nodes), *closure["nodes"]]:
        key = node["file"], node["path_id"]
        if key in index:
            return None
        index[key] = node
    matches = [n for (file, _), n in index.items()
               if file == serialized_file and n.get("status") == "script_generated"
               and assembly_class(n, index) == "VeggiesLevel"]
    if len(matches) != 1:
        return None
    level = matches[0]
    owner = reference_target(level, "/m_GameObject", index)
    flags = serialized_boundary_flags(level)
    if (owner is None or owner["type"] != "GameObject"
        or flags["status"] != "original_serialized_bounds_verified"):
        return None
    sides = ("left", "right", "top", "bottom")
    return {"scene": "level12", "script": "Assembly-CSharp::VeggiesLevel",
            "extents_in_original_field_order": [level["fields"]["bounds"][side] for side in sides],
            "boot_enabled_in_original_side_order": [flags["boot_enabled"][side] for side in sides]}


def prove_veggies_boot_contract(serialized_file, local_nodes, closure):
    index = {}
    for node in [*({**n, "file": serialized_file} for n in local_nodes), *closure["nodes"]]:
        key = node["file"], node["path_id"]
        if key in index:
            return {"status": "ambiguous_object_namespace"}
        index[key] = node
    roots = [n for (file, _), n in index.items()
             if file == serialized_file and assembly_class(n, index) == "VeggiesLevel"]
    if len(roots) != 1:
        return {"status": "original_veggies_level_script_not_unique", "level_candidates": len(roots)}
    level = roots[0]
    level_owner = reference_target(level, "/m_GameObject", index)
    if not level_owner or level_owner["type"] != "GameObject":
        return {"status": "original_veggies_level_owner_missing"}
    resources = reference_target(level, "/LevelResources", index)
    if not resources or assembly_class(resources, index) != "LevelResources":
        return {"status": "original_level_resources_unverified"}
    player = reference_target(resources, "/levelPlayer", index)
    if not player or assembly_class(player, index) != "LevelPlayerController":
        return {"status": "original_level_player_controller_unverified"}
    owner = reference_target(player, "/m_GameObject", index)
    if not owner or owner["type"] != "GameObject":
        return {"status": "original_player_prefab_owner_missing"}
    expected_ids = {"owner": (owner["file"], owner["path_id"]), "player": (player["file"], player["path_id"])}
    classes, collisions, seen = Counter(), Counter(), set()
    for ref in owner["references"]:
        field = ref["field"]
        if not field.startswith("/m_Component/"):
            continue
        component = reference_target(owner, field, index)
        if not component or (component["file"], component["path_id"]) in seen:
            continue
        seen.add((component["file"], component["path_id"]))
        back = reference_target(component, "/m_GameObject", index)
        if not back or (back["file"], back["path_id"]) != expected_ids["owner"]:
            continue
        label = assembly_class(component, index)
        if label in {"LevelPlayerMotor", "PlayerInput", "PlayerStatsManager"}:
            classes[label] += 1
        if component["type"] in COLLIDERS:
            collisions[component["type"]] += 1
    if expected_ids["player"] not in seen:
        return {"status": "original_player_controller_reverse_link_unverified"}
    return {"status": "original_level_player_template_verified",
            "owner_verified_script_counts": dict(sorted(classes.items())),
            "owner_verified_collider_counts": dict(sorted(collisions.items())),
            "boundary_flags": serialized_boundary_flags(level),
            "covers_runtime_instantiation": False}


def collision_owner_summary(serialized_file, local_nodes, closure):
    index = {(n["file"], n["path_id"]): n
             for n in [*({**x, "file": serialized_file} for x in local_nodes), *closure["nodes"]]}
    layers = Counter()
    trigger = Counter()
    unresolved = 0
    for key, node in index.items():
        if node["type"] not in COLLIDERS:
            continue
        owner = reference_target(node, "/m_GameObject", index)
        if not owner or owner["type"] != "GameObject":
            unresolved += 1
            continue
        reverse = False
        for ref in owner["references"]:
            if not ref["field"].startswith("/m_Component/"):
                continue
            target = reference_target(owner, ref["field"], index)
            if target and (target["file"], target["path_id"]) == key:
                reverse = True
                break
        fields = owner.get("fields", {})
        layer = fields.get("m_Layer")
        if not reverse or type(layer) is not int or not 0 <= layer < 32:
            unresolved += 1
            continue
        layers[layer] += 1
        if layer == 20:
            value = node.get("fields", {}).get("m_IsTrigger")
            trigger[{True: "trigger", False: "nontrigger"}[value]
                    if type(value) is bool else "unverified"] += 1
    return {"owner_verified_layer_counts": dict(sorted(layers.items())),
            "ground_mask_definition_trigger_counts": dict(sorted(trigger.items())),
            "owner_or_layer_unverified": unresolved, "covers_runtime_instances": False}
