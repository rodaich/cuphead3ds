#!/usr/bin/env python3
"""Export one original Unity level's object graph, not a playable stage.

Unity path IDs are scoped to a serialized file. The graph resolves only local
PPtrs in the selected levelN and preserves every external identity as an
explicit dependency. No external paths are opened or guessed from basenames.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path

try:
    from .cuphead_stage_index import StageIndexError, create_index, data_directory, select_scene
except ImportError:
    from cuphead_stage_index import StageIndexError, create_index, data_directory, select_scene


TRANSFORMS = {"Transform", "RectTransform"}
COLLIDERS = {
    "BoxCollider2D", "CircleCollider2D", "CapsuleCollider2D", "EdgeCollider2D",
    "PolygonCollider2D", "CompositeCollider2D", "TilemapCollider2D",
}
COMMON_COMPONENT_FIELDS = {"m_Enabled"}
COLLIDER_FIELDS = {
    "m_Offset", "m_Size", "m_Radius", "m_EdgeRadius", "m_Direction",
    "m_Points", "m_Paths", "m_IsTrigger", "m_Density", "m_UsedByEffector",
    "m_UsedByComposite", "m_AutoTiling", "m_UseDelaunayMesh",
}
TYPE_FIELDS = {
    "GameObject": {"m_Name", "m_Layer", "m_Tag", "m_IsActive"},
    "Transform": {"m_LocalPosition", "m_LocalRotation", "m_LocalScale", "m_RootOrder"},
    "RectTransform": {"m_LocalPosition", "m_LocalRotation", "m_LocalScale", "m_RootOrder",
                      "m_AnchorMin", "m_AnchorMax", "m_AnchoredPosition", "m_SizeDelta", "m_Pivot"},
    "Rigidbody2D": {"m_BodyType", "m_Simulated", "m_UseFullKinematicContacts", "m_UseAutoMass",
                    "m_Mass", "m_LinearDrag", "m_AngularDrag", "m_GravityScale", "m_Constraints",
                    "m_Interpolate", "m_SleepingMode", "m_CollisionDetection"},
    "SpriteRenderer": {"m_SortingLayerID", "m_SortingOrder", "m_Color", "m_FlipX", "m_FlipY",
                       "m_DrawMode", "m_Size"},
    "Camera": {"orthographic", "orthographic size", "field of view", "near clip plane",
               "far clip plane", "m_Depth", "m_CullingMask"},
    "MonoScript": {"m_Name", "m_ClassName", "m_Namespace", "m_AssemblyName"},
}


def plain(value, depth=0):
    """Copy finite JSON metadata only; never export object or resource bytes."""
    if depth > 40:
        raise ValueError("metadata nesting limit exceeded")
    if value is None or type(value) in (bool, int, str):
        return value
    if type(value) is float and math.isfinite(value):
        return value
    if isinstance(value, (list, tuple)):
        return [plain(item, depth + 1) for item in value]
    if isinstance(value, dict) and all(isinstance(k, str) for k in value):
        return {k: plain(item, depth + 1) for k, item in value.items()}
    raise ValueError("non-JSON metadata")


def field_path(prefix, key):
    # RFC 6901 pointer, lossless even for typetree keys with '/' and '~'.
    return prefix + "/" + str(key).replace("~", "~0").replace("/", "~1")


def pptrs(value, field="", depth=0):
    if depth > 64:
        raise ValueError("reference nesting limit exceeded")
    if isinstance(value, dict):
        if "m_FileID" in value and "m_PathID" in value:
            yield field, value["m_FileID"], value["m_PathID"]
        else:
            for key, child in value.items():
                yield from pptrs(child, field_path(field, key), depth + 1)
    elif isinstance(value, (list, tuple)):
        for index, child in enumerate(value):
            yield from pptrs(child, field_path(field, index), depth + 1)


def external_table(serialized):
    result = []
    for file_id, entry in enumerate(getattr(serialized, "externals", ()) or (), 1):
        guid = getattr(entry, "guid", None)
        if isinstance(guid, (bytes, bytearray, memoryview)):
            guid = bytes(guid).hex()
        elif guid is not None and not isinstance(guid, str):
            guid = None
        name, kind = getattr(entry, "path", None), getattr(entry, "type", None)
        result.append({"file_id": file_id, "path": name if isinstance(name, str) else None,
                       "guid": guid, "type": kind if type(kind) is int else None})
    return result


def resolve_reference(field, file_id, path_id, objects, externals):
    result = {"field": field, "file_id": file_id if type(file_id) is int else None,
              "path_id": path_id if type(path_id) is int else None}
    if type(file_id) is not int or type(path_id) is not int:
        result["status"] = "invalid_pointer"
    elif file_id < 0 or file_id > len(externals):
        result["status"] = "invalid_file_id"
    elif path_id == 0:
        result["status"] = "null"
    elif file_id != 0:
        result["status"] = "unresolved_external"
    elif path_id in objects:
        result.update(status="resolved_local", target_type=objects[path_id])
    else:
        result["status"] = "unresolved_local"
    return result


def graph_relations(nodes):
    """Derive local roots and hierarchy mismatches from decoded pointer fields."""
    issues, roots, transforms = [], [], {}
    objects = {node["path_id"]: node for node in nodes}
    for node in nodes:
        kind, pid = node["type"], node["path_id"]
        refs = {ref["field"]: ref for ref in node["references"]}
        if kind in TRANSFORMS and node["status"] == "decoded":
            parent = refs.get("/m_Father")
            owner = refs.get("/m_GameObject")
            children = [ref for field, ref in refs.items()
                        if field.startswith("/m_Children/") and field.count("/") == 2]
            node["hierarchy"] = {"parent": parent, "children": children, "game_object": owner}
            transforms[pid] = node
            if parent is None:
                issues.append({"object": pid, "issue": "missing_transform_parent_field"})
            elif parent["status"] == "null":
                roots.append(pid)
            elif parent["status"] == "resolved_local" and parent["target_type"] not in TRANSFORMS:
                issues.append({"object": pid, "issue": "parent_is_not_transform", "target": parent["path_id"]})
            if owner is None or owner["status"] == "null":
                issues.append({"object": pid, "issue": "missing_transform_game_object"})
            elif owner["status"] == "resolved_local" and owner["target_type"] != "GameObject":
                issues.append({"object": pid, "issue": "transform_owner_is_not_game_object",
                               "target": owner["path_id"]})
        elif kind == "GameObject":
            components = [ref for field, ref in refs.items() if field.startswith("/m_Component/")]
            node["components"] = components
            for ref in components:
                if ref["status"] == "resolved_local":
                    comp = objects[ref["path_id"]]
                    comp_owner = next((ptr for ptr in comp["references"] if ptr["field"] == "/m_GameObject"), None)
                    if comp_owner is not None and (comp_owner["status"] != "resolved_local"
                                                  or comp_owner["path_id"] != pid):
                        issues.append({"object": pid, "issue": "component_owner_mismatch", "target": ref["path_id"]})

    parent_of, listed_by_parent = {}, {}
    for pid, node in transforms.items():
        parent = node["hierarchy"]["parent"]
        if parent is not None and parent["status"] == "resolved_local" and parent["path_id"] in transforms:
            parent_of[pid] = parent["path_id"]
        child_ids = set()
        listed_by_parent[pid] = child_ids
        for child in node["hierarchy"]["children"]:
            if child["status"] != "resolved_local":
                continue
            cid = child["path_id"]
            if child["target_type"] not in TRANSFORMS:
                issues.append({"object": pid, "issue": "child_is_not_transform", "target": cid})
            elif cid in transforms:
                reverse = transforms[cid]["hierarchy"]["parent"]
                if reverse is None or reverse["status"] != "resolved_local" or reverse["path_id"] != pid:
                    issues.append({"object": pid, "issue": "child_parent_mismatch", "target": cid})
            if cid in child_ids:
                issues.append({"object": pid, "issue": "duplicate_transform_child", "target": cid})
            child_ids.add(cid)
    for child, parent in parent_of.items():
        if child not in listed_by_parent[parent]:
            issues.append({"object": child, "issue": "parent_missing_child", "target": parent})

    # Parent links are a functional graph. Iterate rather than Python-recursing.
    complete = set()
    for start in parent_of:
        trail, visited = [], set()
        cursor = start
        while cursor in parent_of and cursor not in complete and cursor not in visited:
            visited.add(cursor)
            trail.append(cursor)
            cursor = parent_of[cursor]
        if cursor in visited:
            issues.append({"object": cursor, "issue": "transform_parent_cycle"})
        complete.update(trail)
    return roots, issues


def stage_graph(install: Path, selector: str, *, loader=None) -> dict:
    if loader is None:
        try:
            import UnityPy
        except ImportError as exc:
            raise StageIndexError("UnityPy missing; install it with python -m pip install UnityPy") from exc
        loader = UnityPy.load
    data = data_directory(install)
    selection = select_scene(create_index(data, loader=loader), selector, require_level=True)
    level_path = data / selection["serialized_level"]
    try:
        objects = list(loader(str(level_path)).objects)
        if not objects:
            raise StageIndexError("selected level has no readable Unity objects")
        serialized = objects[0].assets_file
        if serialized is None or serialized.name.casefold() != level_path.name.casefold() or any(
                obj.assets_file is not serialized for obj in objects):
            raise StageIndexError("expected one serialized scene file; refusing a merged Unity object namespace")
        object_types = {}
        for obj in objects:
            pid = obj.path_id
            if type(pid) is not int or pid == 0 or pid in object_types:
                raise StageIndexError("invalid or duplicate local Unity path ID")
            object_types[pid] = obj.type.name
        externals = external_table(serialized)
    except StageIndexError:
        raise
    except Exception as exc:
        raise StageIndexError(f"cannot read selected Unity scene: {type(exc).__name__}") from exc

    result, edge_status = [], Counter()
    for obj in sorted(objects, key=lambda item: item.path_id):
        kind = object_types[obj.path_id]
        node = {"path_id": obj.path_id, "type": kind, "status": "decoded", "fields": {}, "references": []}
        try:
            parser = getattr(obj, "parse_as_dict", None) or obj.read_typetree
            tree = parser()
            if not isinstance(tree, dict):
                raise ValueError("typetree did not return a dictionary")
            refs = [resolve_reference(field, file_id, pid, object_types, externals)
                    for field, file_id, pid in pptrs(tree)]
            node["references"] = refs
            edge_status.update(ref["status"] for ref in refs)
            wanted = TYPE_FIELDS.get(kind, set()) | COMMON_COMPONENT_FIELDS
            if kind in COLLIDERS:
                wanted |= COLLIDER_FIELDS
            node["fields"] = {key: plain(tree[key]) for key in sorted(wanted & tree.keys())}
        except Exception as exc:
            node.update(status="typetree_error", error_type=type(exc).__name__)
        result.append(node)

    roots, issues = graph_relations(result)
    unresolved = sum(n for status, n in edge_status.items() if status not in {"null", "resolved_local"})
    failures = sum(node["status"] != "decoded" for node in result)
    return {
        "schema": 1, "scene": selection, "serialized_file": level_path.name,
        "external_files": externals, "objects": result, "transform_roots": roots,
        "graph_issues": issues,
        "summary": {"object_count": len(result), "types": dict(sorted(Counter(object_types.values()).items())),
                    "reference_status": dict(sorted(edge_status.items())), "unresolved_references": unresolved,
                    "typetree_errors": failures, "local_closed": (
                        failures == 0 and not issues and
                        all(status in {"null", "resolved_local", "unresolved_external"} for status in edge_status)
                    ), "fully_closed": unresolved == 0 and failures == 0 and not issues},
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installation", type=Path, help="Cuphead install folder or Cuphead_Data")
    parser.add_argument("--scene", required=True, help="exact Unity scene path or build index")
    parser.add_argument("--summary-only", action="store_true",
                        help="omit object details and external paths for CI reporting")
    parser.add_argument("--require-closed", action="store_true",
                        help="fail if any dependency, object or hierarchy is unproven")
    args = parser.parse_args(argv)
    try:
        graph = stage_graph(args.installation, args.scene)
    except (OSError, StageIndexError) as exc:
        print(f"stage graph: {exc}", file=sys.stderr)
        return 1
    if args.summary_only:
        graph = {k: graph[k] for k in ("schema", "scene", "summary")}
    print(json.dumps(graph, indent=2, allow_nan=False))
    if args.require_closed and not graph["summary"]["fully_closed"]:
        print("stage graph: the selected stage contains unresolved data", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
