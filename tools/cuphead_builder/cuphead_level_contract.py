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
            "covers_runtime_instantiation": False}
