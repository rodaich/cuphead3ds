"""Prepare the original Root Pack structural inventory for a native loader.

The plan is private. It describes the authored hierarchy, exact Transform
words, and all component identities in serialized slot order. It does not
instantiate components, guess script layouts, or assert Unity query order.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import struct

try:
    from .cuphead_levels_private_data import exclusive_write
    from .cuphead_stage_graph import stage_graph, RELEASE_ROOT_ORDER_ABSENT
    from .cuphead_stage_index import data_directory
except ImportError:
    from cuphead_levels_private_data import exclusive_write
    from cuphead_stage_graph import stage_graph, RELEASE_ROOT_ORDER_ABSENT
    from cuphead_stage_index import data_directory


class WorldPlanError(ValueError):
    pass


def need(ok, label):
    if not ok:
        raise WorldPlanError(label)


TRANSFORMS = {"Transform", "RectTransform"}
CAPACITY = 256  # Native scene membership table.
COMPONENT_SLOT = re.compile(r"/m_Component/([0-9]+)(?:/component|/second)?")
CHILD_SLOT = re.compile(r"/m_Children/([0-9]+)")


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def bits(fields, key, axes):
    vector = fields.get(key)
    need(isinstance(vector, dict) and set(vector) == set(axes), "stage_world_transform_vector_shape")
    output = []
    for axis in axes:
        x = vector[axis]
        need(type(x) is float and math.isfinite(x), "stage_world_transform_number_shape")
        try:
            word, = struct.unpack("<I", struct.pack("<f", x))
            check, = struct.unpack("<f", struct.pack("<I", word))
        except (OverflowError, struct.error):
            raise WorldPlanError("stage_world_transform_number_range") from None
        need(check == x, "stage_world_transform_not_binary32")
        output.append(word)
    return output


def refs(node):
    result = {}
    for ptr in node["references"]:
        field = ptr["field"]
        need(field not in result, "stage_world_duplicate_pointer_field")
        result[field] = ptr
    return result


def slots(pointers, prefix, pattern):
    result = {}
    for path, row in pointers.items():
        if not path.startswith(prefix):
            continue
        m = pattern.fullmatch(path)
        need(m and len(m[1]) <= 3, "stage_world_bad_serialized_slot_path")
        ix = int(m[1])
        need(ix not in result, "stage_world_duplicate_serialized_slot")
        result[ix] = row
    need(set(result) == set(range(len(result))), "stage_world_noncontiguous_serialized_slots")
    return [result[i] for i in range(len(result))]


def linked(ptr, nodes, kinds=None, allow_null=False):
    need(isinstance(ptr, dict) and ptr.get("file_id") == 0,
         "stage_world_nonlocal_structural_reference")
    target = ptr.get("path_id")
    if allow_null and target == 0 and ptr.get("status") == "null":
        return None
    node = nodes.get(target)
    need(node is not None and ptr.get("status") == "resolved_local" and
         node["type"] == ptr.get("target_type") and (kinds is None or node["type"] in kinds),
         "stage_world_bad_structural_reference")
    return target


def build_plan(graph, *, boot=False,title=False):
    selected = graph["scene"]
    need(not (boot and title),"stage_world_wrong_original_destination")
    index,file=(0,"level0") if boot else (1,"level1") if title else (12,"level12")
    expected="scene_title" if title else "scene_level_veggies"
    need(graph.get("schema")==1 and graph.get("serialized_file")==file and
         selected.get("serialized_level")==file and type(selected.get("build_index")) is int and
         selected["build_index"]==index and
         (boot or Path(selected.get("scene_path","")).stem==expected),
         "stage_world_wrong_original_destination")
    need(graph.get("graph_issues") == [], "stage_world_source_graph_inconsistent")
    nodes = {}
    for row in graph["objects"]:
        pid = row["path_id"]
        need(integer(pid, -(1 << 63), (1 << 63) - 1) and pid and pid not in nodes,
             "stage_world_invalid_source_id")
        nodes[pid] = row
    games = {pid for pid, node in nodes.items() if node["type"] == "GameObject"}
    transforms = {pid for pid, node in nodes.items() if node["type"] in TRANSFORMS}
    need(games and len(games) == len(transforms), "stage_world_incomplete_transform_inventory")
    owners, all_components = {}, set()
    for game in sorted(games):
        go = nodes[game]
        gf = go["fields"]
        need(go["status"] == "decoded" and type(gf.get("m_Name")) is str and
             (type(gf.get("m_IsActive")) is bool or integer(gf.get("m_IsActive"), 0, 1)) and
             integer(gf.get("m_Layer"), 0, 31) and integer(gf.get("m_Tag"), 0, 65535),
             "stage_world_bad_game_object_state")
        components = []
        own_transform = []
        for ptr in slots(refs(go), "/m_Component/", COMPONENT_SLOT):
            cid = linked(ptr, nodes)
            comp = nodes[cid]
            cr = refs(comp)
            need(cid not in all_components and cid not in games and
                 linked(cr.get("/m_GameObject"), nodes, {"GameObject"}) == game,
                 "stage_world_component_owner_mismatch")
            all_components.add(cid)
            if cid in transforms:
                own_transform.append(cid)
            components.append({"path_id": cid, "type": comp["type"], "source_status": comp["status"]})
        need(len(own_transform) == 1, "stage_world_missing_unique_owner_transform")
        t, = own_transform
        tr = nodes[t]
        tf, tp = tr["fields"], refs(tr)
        need(tr["status"] == "decoded", "stage_world_transform_typetree_unverified")
        if "m_RootOrder" in tf:
            need(integer(tf["m_RootOrder"], -0x80000000, 0x7FFFFFFF),
                 "stage_world_authored_root_order_not_int32")
            root_order=tf["m_RootOrder"]
        else:
            need(tr.get("root_order_storage")==RELEASE_ROOT_ORDER_ABSENT,
                 "stage_world_authored_root_order_missing")
            # Retain unknown order explicitly; never coerce to zero or
            # substitute serialized IDs for original root sibling order.
            root_order=None
        parent = linked(tp.get("/m_Father"), nodes, TRANSFORMS, allow_null=True)
        children = [linked(p, nodes, TRANSFORMS) for p in slots(tp, "/m_Children/", CHILD_SLOT)]
        need(len(children) == len(set(children)), "stage_world_repeated_child")
        owners[t] = {"game_object": game, "transform": t, "transform_type": tr["type"],
                     "active_self": bool(gf["m_IsActive"]), "name": gf["m_Name"], "layer": gf["m_Layer"],
                     "tag": gf["m_Tag"], "parent": parent, "children": children,
                     "root_order": root_order,
                     "position_words": bits(tf, "m_LocalPosition", "xyz"),
                     "rotation_words": bits(tf, "m_LocalRotation", "xyzw"),
                     "scale_words": bits(tf, "m_LocalScale", "xyz"),
                     "components": components}
    # Title is a bounded source inventory, not admission to an arena. Its
    # later native materializer must still prove its own live capacity.
    need(len(all_components) <= (2048 if title else CAPACITY), "stage_world_exceeds_native_membership")
    for pid, node in nodes.items():
        if any(p.get("field") == "/m_GameObject" for p in node["references"]):
            need(pid in all_components, "stage_world_unlisted_component")
    roots = [t for t, row in owners.items() if row["parent"] is None]
    need(roots and len(graph["transform_roots"]) == len(roots) and set(graph["transform_roots"]) == set(roots),
         "stage_world_unverified_root_set")
    # Keep raw root_order per root, but canonicalize independent file output
    # by path ID. Neither path IDs nor sibling order prove FindObjectsOfType.
    groups, visited = [], set()
    for root in sorted(roots):
        stack, rows = [root], []
        while stack:
            cursor = stack.pop()
            need(cursor not in visited, "stage_world_repeated_or_cyclic_owner")
            visited.add(cursor)
            row = owners[cursor]
            rows.append(row)
            for child in row["children"]:
                need(owners[child]["parent"] == cursor, "stage_world_child_parent_mismatch")
            stack.extend(reversed(row["children"]))
        groups.append({"root": root, "owners": rows})
    need(visited == transforms, "stage_world_unreachable_owner")
    return {"schema": 1, "status": ("verified_original_boot_structure" if boot else
            "verified_original_title_structure" if title else "verified_original_root_pack_structure"),
            "build_index": index, "serialized_file": file, "roots": groups,
            "covers_native_instantiation": False, "covers_native_component_state": False,
            "covers_unity_query_order": False, "covers_root_sibling_order": False}


def summary(plan):
    groups = plan["roots"]
    owners = [o for g in groups for o in g["owners"]]
    state = Counter(c["source_status"] for o in owners for c in o["components"])
    return {k:v for k,v in plan.items() if k != "roots" and k != "serialized_sha256"} | {
        "root_count": len(groups), "owner_count": len(owners),
        "component_count": sum(state.values()),
        "roots_missing_serialized_ordinal": sum(g["owners"][0]["root_order"] is None for g in groups), "component_source_status": dict(sorted(state.items())),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installation", type=Path)
    parser.add_argument("--private-output", type=Path)
    args = parser.parse_args()
    try:
        source = data_directory(args.installation) / "level12"
        need(source.is_file() and not source.is_symlink(), "stage_world_unverified_serialized_file")
        def digest():
            with source.open("rb") as fh:
                return hashlib.file_digest(fh, "sha256").hexdigest()
        before = digest()
        plan = build_plan(stage_graph(args.installation, "12", expand_externals=False,
                                      generate_script_fields=True))
        need(before == digest(), "stage_world_serialized_input_changed")
        plan["serialized_sha256"] = before
        if args.private_output:
            exclusive_write(args.private_output, json.dumps(plan, sort_keys=True).encode("utf-8"))
        result = summary(plan)
    except WorldPlanError as exc:
        result = {"status": "original_root_pack_structure_unverified", "reason": str(exc)}
    except Exception:
        result = {"status": "original_root_pack_structure_unverified", "reason": "stage_world_source_unavailable"}
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
