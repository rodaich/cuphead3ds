"""Private, metadata-only plan for the exact serialized Veggies player template.

No CLI/export. Plan is not a Unity Instantiate implementation. Do not upload
or log the returned object identities, transforms, or serialized references.
"""
from collections import Counter, deque
import json
from math import isfinite
import os
import re
import struct

try:
    from .cuphead_level_contract import assembly_class, COLLIDERS
    from .cuphead_prefab_sprite_source import appearance_words, SpriteSourceError
    from .cuphead_prefab_animator_source import animator_setting_words, AnimatorSourceError
except ImportError:
    from cuphead_level_contract import assembly_class, COLLIDERS
    from cuphead_prefab_sprite_source import appearance_words, SpriteSourceError
    from cuphead_prefab_animator_source import animator_setting_words, AnimatorSourceError

ROLES = frozenset({
    "LevelPlayerController", "LevelPlayerMotor", "PlayerInput", "PlayerStatsManager",
    "PlayerCameraController", "LevelPlayerAnimationController",
    "LevelPlayerWeaponManager", "LevelPlayerColliderManager",
})
TRANSFORMS = {"Transform", "RectTransform"}
SCENE = "Assets/_CUPHEAD/Scenes/Levels/scene_level_veggies.unity"
COMPONENT = re.compile(r"/m_Component/(0|[1-9][0-9]*)/component\Z")
CHILD = re.compile(r"/m_Children/(0|[1-9][0-9]*)\Z")


class PlayerTemplateError(ValueError):
    """Reason codes deliberately exclude implementation-owned raw values."""


def need(value, reason):
    if not value:
        raise PlayerTemplateError(reason)


def identity(node):
    return (node["file"], node["path_id"], node["type"])


def unique_ref(node, field):
    refs = [x for x in node["references"] if x.get("field") == field]
    need(len(refs) == 1, "player_template_required_reference_not_unique")
    return refs[0]


def ordered(node, prefix, pattern):
    rows = {}
    for ref in node["references"]:
        field = ref.get("field")
        if not isinstance(field, str) or not field.startswith(prefix):
            continue
        match = pattern.fullmatch(field)
        need(match is not None and len(match[1]) <= 6, "player_template_bad_order_field")
        ordinal = int(match[1])
        need(ordinal not in rows, "player_template_duplicate_order_slot")
        rows[ordinal] = ref
    need(set(rows) == set(range(len(rows))), "player_template_missing_order_slot")
    return [rows[i] for i in range(len(rows))]


def bit(value):
    need(type(value) is bool or (type(value) is int and value in (0, 1)),
         "player_template_unverified_activity")
    return int(value)


def pose(nodes):
    result = {}
    for field, axes in (("m_LocalPosition", "xyz"), ("m_LocalRotation", "xyzw"),
                        ("m_LocalScale", "xyz")):
        vec = nodes.get(field)
        need(isinstance(vec, dict) and set(vec) == set(axes), "player_template_unverified_pose")
        try:
            numbers = tuple(vec[k] for k in axes)
            need(all(type(n) is float and isfinite(n) for n in numbers), "player_template_unverified_pose")
            raw = struct.pack("<" + "f"*len(axes), *numbers)
            need(struct.unpack("<" + "f"*len(axes), raw) == numbers,
                 "player_template_pose_not_binary32")
            result[field] = struct.unpack("<" + "I"*len(axes), raw)
        except (OverflowError, struct.error) as exc:
            raise PlayerTemplateError("player_template_unverified_pose") from exc
    return result


def plan_private_player_template(graph, load_missing=None, *, private_animator_sources=None):
    """Read an in-memory detailed stage_graph report, never a summary-only artifact."""
    scene = graph.get("scene", {})
    need(scene.get("build_index") == 12 and scene.get("scene_path") == SCENE
         and graph.get("serialized_file") == "level12", "wrong_original_player_template_scene")
    closure = graph.get("external_closure")
    need(isinstance(closure, dict) and isinstance(closure.get("nodes"), list),
         "player_template_external_closure_required")
    idx = {}
    for node in [*({**x, "file": "level12"} for x in graph["objects"]), *closure["nodes"]]:
        file, pid, kind = identity(node)
        need(isinstance(file, str) and file and type(pid) is int and pid != 0 and isinstance(kind, str)
             and (file, pid) not in idx, "ambiguous_player_template_identity")
        idx[file, pid] = node

    loads = 0

    def follow(node, ref, expected=None, allow_null=False):
        nonlocal loads
        state, file_id, pid = ref.get("status"), ref.get("file_id"), ref.get("path_id")
        if allow_null and state == "null":
            need(type(file_id) is int and type(pid) is int and file_id == pid == 0,
                 "player_template_noncanonical_null")
            return None
        if state == "resolved_local":
            need(type(file_id) is int and file_id == 0, "player_template_invalid_file_id")
            file = node["file"]
        else:
            need(state == "resolved_external" and type(file_id) is int and file_id > 0,
                 "player_template_unresolved_structural_reference")
            file = ref.get("target_file")
        need(type(pid) is int and pid != 0, "player_template_invalid_path_id")
        target = idx.get((file, pid))
        if target is None and load_missing is not None:
            need(loads < 1024, "player_template_targeted_decode_budget")
            loads += 1
            target = load_missing(file, pid, ref.get("target_type"))
            if target is not None:
                need(identity(target) == (file, pid, ref.get("target_type")),
                     "player_template_lazy_identity_mismatch")
                idx[file, pid] = target
        need(target is not None, "player_template_target_not_in_graph_frontier")
        target_type = target["type"]
        need(target_type == ref.get("target_type") and (expected is None or target_type in expected),
             "player_template_reference_type_mismatch")
        return target

    def exact_script(node):
        if node["type"] != "MonoBehaviour":
            return None
        script = follow(node, unique_ref(node, "/m_Script"), {"MonoScript"})
        s = script.get("fields", {})
        need(all(isinstance(s.get(k), str) for k in ("m_AssemblyName", "m_Namespace", "m_ClassName"))
             and s["m_AssemblyName"] and s["m_ClassName"], "player_template_unverified_MonoScript")
        return (s["m_AssemblyName"], s["m_Namespace"], s["m_ClassName"], identity(script))

    matches = [node for (file, _), node in idx.items() if file == "level12"
               and assembly_class(node, idx) == "VeggiesLevel"]
    need(len(matches) == 1, "player_template_VeggiesLevel_not_unique")
    level = matches[0]
    need(exact_script(level) is not None, "player_template_unverified_VeggiesLevel")
    resources = follow(level, unique_ref(level, "/LevelResources"), {"MonoBehaviour"})
    need(exact_script(resources) is not None and assembly_class(resources, idx) == "LevelResources",
         "player_template_wrong_LevelResources")
    controller = follow(resources, unique_ref(resources, "/levelPlayer"), {"MonoBehaviour"})
    need(exact_script(controller) is not None and assembly_class(controller, idx) == "LevelPlayerController",
         "player_template_wrong_levelPlayer")
    owner = follow(controller, unique_ref(controller, "/m_GameObject"), {"GameObject"})

    rows, seen, instances = [], set(), {}
    queue = deque([(owner, None, None)])
    while queue:
        go, expected_transform, parent = queue.popleft()
        go_identity = identity(go)
        need(go_identity not in seen and len(rows) < 512, "player_template_cycle_or_capacity")
        seen.add(go_identity)
        need(go.get("status") == "decoded", "player_template_undecoded_GameObject")
        members, scripts, collisions, transform_candidates = [], {}, [], []
        for ordinal, ref in enumerate(ordered(go, "/m_Component/", COMPONENT)):
            comp = follow(go, ref)
            cid = identity(comp)
            need(cid not in instances, "player_template_duplicate_component")
            instances[cid] = comp
            back = follow(comp, unique_ref(comp, "/m_GameObject"), {"GameObject"})
            need(identity(back) == go_identity, "player_template_component_owner_mismatch")
            status = comp.get("status")
            need(status in {"decoded", "script_generated", "script_header"},
                 "player_template_unverified_component")
            fields = comp.get("fields", {})
            script = exact_script(comp)
            if script is not None and script[0] in ("Assembly-CSharp", "Assembly-CSharp.dll") and script[1] == "":
                if script[2] in ROLES:
                    need(script[2] not in scripts, "player_template_duplicate_role")
                    scripts[script[2]] = cid
            if comp["type"] in COLLIDERS:
                collisions.append(cid)
            if comp["type"] in TRANSFORMS:
                transform_candidates.append(comp)
            enabled = bit(fields["m_Enabled"]) if "m_Enabled" in fields else None
            if comp["type"] == "MonoBehaviour":
                need(enabled is not None, "player_template_missing_script_enabled")
            member = {"ordinal": ordinal, "identity": cid, "script": script,
                      "enabled": enabled, "metadata_status": status}
            if comp["type"] == "SpriteRenderer" and status == "decoded":
                try:
                    member["simple_sprite_appearance"] = appearance_words(fields)
                except SpriteSourceError:
                    pass  # Structure still verified; unsupported appearance remains unknown.
            if comp["type"] == "Animator" and status == "decoded":
                try:
                    settings = (fields if private_animator_sources is None else private_animator_sources.get(cid))
                    member["private_animator_settings"] = animator_setting_words(settings)
                    need(enabled == member["private_animator_settings"][0], "player_template_animator_enabled_mismatch")
                except AnimatorSourceError:
                    pass  # Structure does not establish the Animator's authored settings.
            members.append(member)
        need(len(transform_candidates) == 1, "player_template_transform_not_unique")
        transform = transform_candidates[0]
        tid = identity(transform)
        need(transform.get("status") == "decoded" and
             (expected_transform is None or expected_transform == tid),
             "player_template_unverified_transform")
        father = follow(transform, unique_ref(transform, "/m_Father"), TRANSFORMS, allow_null=True)
        need((identity(father) if father else None) == parent, "player_template_transform_parent_mismatch")
        if parent is None:
            need(transform["type"] == "Transform" and set(scripts) == ROLES
                 and scripts["LevelPlayerController"] == identity(controller) and collisions,
                 "player_template_required_root_role_unverified")
        for child_ref in ordered(transform, "/m_Children/", CHILD):
            child = follow(transform, child_ref, TRANSFORMS)
            child_go = follow(child, unique_ref(child, "/m_GameObject"), {"GameObject"})
            queue.append((child_go, identity(child), tid))
        instances[go_identity] = go
        owner_fields = go.get("fields", {})
        layer, raw_tag = owner_fields.get("m_Layer"), owner_fields.get("m_Tag")
        need(type(layer) is int and 0 <= layer < 32, "player_template_unverified_layer")
        need(raw_tag is None or (type(raw_tag) is int and 0 <= raw_tag <= 0xffff),
             "player_template_unverified_serialized_tag_slot")
        rows.append({"owner": go_identity, "transform": tid, "parent_transform": parent,
                     "active_self": bit(owner_fields.get("m_IsActive")), "layer": layer,
                     "raw_tag_slot": raw_tag,  # Not equivalent to a runtime TagManager name.
                     "local_pose_words": pose(transform.get("fields", {})),
                     "components": members})

    def saved_pointers(source):
        result, seen_fields = [], set()
        for ref in source["references"]:
            field = ref.get("field")
            need(isinstance(field, str) and field not in seen_fields, "player_template_duplicate_field_path")
            seen_fields.add(field)
            status = ref.get("status")
            label = "unverified"
            target = None
            if status == "null" and type(ref.get("file_id")) is int and type(ref.get("path_id")) is int \
                    and ref["file_id"] == ref["path_id"] == 0:
                label = "explicit_null"
            elif status in {"resolved_local", "resolved_external"}:
                fid, pid = ref.get("file_id"), ref.get("path_id")
                local = status == "resolved_local"
                file = source["file"] if local else ref.get("target_file")
                kind = ref.get("target_type")
                if (type(fid) is int and (fid == 0 if local else fid > 0)
                        and type(pid) is int and pid != 0
                        and isinstance(file, str) and file and isinstance(kind, str) and kind):
                    key = (file, pid)
                    target = (*key, kind)
                    if target in instances:
                        label = "internal_template"
                    elif key not in idx:
                        label = "declared_not_walked"
                    elif identity(idx[key]) == target:
                        label = "indexed_non_template"
            result.append({"field": field, "classification": label, "target": target,
                           "source_file_id": ref.get("file_id"), "source_path_id": ref.get("path_id")})
        return result

    return {"status": "verified_original_player_template_structure",
            "source_level": identity(level), "source_resources": identity(resources),
            "source_controller": identity(controller), "owners": rows,
            "pointers": [{"source": source, "references": saved_pointers(node)}
                         for source, node in instances.items()],
            "covers_reference_materialization": False, "covers_runtime_instantiation": False}

def summarize_player_template(graph, load_missing=None, native_check=None, private_output=None,
                              source_spawn_check=None, private_scalar_sources=None, private_animator_sources=None):
    """Safe counts only. Detailed plan remains in memory."""
    try:
        plan = plan_private_player_template(graph, load_missing, private_animator_sources=private_animator_sources)
    except PlayerTemplateError as exc:
        return {"status": str(exc), "covers_runtime_instantiation": False}
    rows = plan["owners"]
    components = [c for row in rows for c in row["components"]]
    pointers = Counter(r["classification"] for source in plan["pointers"] for r in source["references"])
    result = {"status": plan["status"], "owners": len(rows), "ordered_components": len(components),
              "root_required_roles": len(ROLES),
              "pointer_class_counts": dict(sorted(pointers.items())),
              "covers_reference_materialization": False, "covers_runtime_instantiation": False}
    if private_output is not None:
        if private_scalar_sources is not None:
            plan["private_strict_scalar_sources"]=[
                {"identity": c["identity"], "words": private_scalar_sources[c["identity"]]}
                for c in components if c["metadata_status"]=="script_generated" and
                c["identity"] in private_scalar_sources
            ]
        try:
            fd = os.open(private_output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump({"schema":1,"plan":plan}, stream, allow_nan=False, separators=(",",":"))
            result["private_plan_written"] = True
        except OSError as exc:
            result["private_plan_written"] = False
            result["private_plan_error"] = type(exc).__name__
    if native_check is not None:
        result["arm11"] = native_check(plan)
    if source_spawn_check is not None:
        result["original_solo_spawn"] = source_spawn_check(plan)
    return result
