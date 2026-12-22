#!/usr/bin/env python3
"""Export one original Unity level's object graph, not a playable stage.

Unity path IDs are scoped to a serialized file. The graph resolves only local
PPtrs in the selected levelN and preserves external identities. Opt-in
first-hop resolution opens only exact, local player .assets declarations.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

try:
    from .cuphead_level_contract import collision_owner_summary, extract_private_veggies_bounds, prove_veggies_boot_contract
    from .cuphead_player_template import PlayerTemplateError, summarize_player_template
    from .cuphead_prefab_sprite_source import verify_sprite_appearance_arm11
    from .cuphead_prefab_animator_source import SERIALIZED_FIELDS as ANIMATOR_FIELDS, verify_animator_settings_arm11
    from .cuphead_prefab_scalar_source import source_rgba,source_scalars
    from .cuphead_original_player_spawn import OriginalSpawnError, private_original_solo_spawn, read_raw_spawn_methods
    from .cuphead_player_template_native import PlayerTemplateNativeError, check_player_template_native
    from .cuphead_level_pose import summarize_veggies_anchor_pose
    from .cuphead_physics_settings import read_settings
    from .cuphead_parent_boot import ParentBootError, plan_active_self, plan_parents
    from .cuphead_parent_native import check_parent_boot
    from .cuphead_script_schema import ManagedScriptSchemas, ScriptSchemaError
    from .cuphead_stage_closure import expand_stage_closure
    from .cuphead_stage_index import StageIndexError, create_index, data_directory, select_scene
except ImportError:
    from cuphead_level_contract import collision_owner_summary, extract_private_veggies_bounds, prove_veggies_boot_contract
    from cuphead_player_template import PlayerTemplateError, summarize_player_template
    from cuphead_prefab_sprite_source import verify_sprite_appearance_arm11
    from cuphead_prefab_animator_source import SERIALIZED_FIELDS as ANIMATOR_FIELDS, verify_animator_settings_arm11
    from cuphead_prefab_scalar_source import source_rgba,source_scalars
    from cuphead_original_player_spawn import OriginalSpawnError, private_original_solo_spawn, read_raw_spawn_methods
    from cuphead_player_template_native import PlayerTemplateNativeError, check_player_template_native
    from cuphead_level_pose import summarize_veggies_anchor_pose
    from cuphead_physics_settings import read_settings
    from cuphead_parent_boot import ParentBootError, plan_active_self, plan_parents
    from cuphead_parent_native import check_parent_boot
    from cuphead_script_schema import ManagedScriptSchemas, ScriptSchemaError
    from cuphead_stage_closure import expand_stage_closure
    from cuphead_stage_index import StageIndexError, create_index, data_directory, select_scene


TRANSFORMS = {"Transform", "RectTransform"}
COLLIDERS = {
    "BoxCollider2D", "CircleCollider2D", "CapsuleCollider2D", "EdgeCollider2D",
    "PolygonCollider2D", "CompositeCollider2D", "TilemapCollider2D",
}
COMMON_COMPONENT_FIELDS = {"m_Enabled"}
PHYSICS_FRONTIER = TRANSFORMS | COLLIDERS | {
    "GameObject", "MonoBehaviour", "MonoScript", "Prefab", "PrefabInstance",
    "Rigidbody2D", "PhysicsMaterial2D", "PlatformEffector2D", "CompositeCollider2D",
}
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
    "AudioSource": {"m_PlayOnAwake", "Loop", "Mute", "Spatialize", "SpatializePostEffects",
                    "BypassEffects", "BypassListenerEffects", "BypassReverbZones", "Priority",
                    "rolloffMode", "m_Volume", "m_Pitch", "DopplerLevel", "MinDistance", "MaxDistance", "Pan2D"},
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


class LocalExternalResolver:
    def __init__(self, data, loader, schemas=None, physics_only=False, private_scalars=None, private_animators=None):
        self.schemas = schemas
        self.private_scalars = private_scalars
        self.private_rgba = None
        self.private_animators = private_animators
        self.physics_only = physics_only
        self.data, self.loader = data.resolve(strict=True), loader
        self.entries = {}
        for item in data.iterdir():
            self.entries.setdefault(item.name.casefold(), []).append(item)
        self.cache, self.targets = {}, {}
        self.readers, self.paths_by_name, self.external_lists = {}, {}, {}

    def _load(self, path):
        if path not in self.cache:
            objects = None
            try:
                env = self.loader(str(path))
                candidate = list(env.objects)
                serialized = candidate[0].assets_file if candidate else None
                if (serialized is not None and getattr(env, "file", None) is serialized
                        and serialized.name.casefold() == path.name.casefold()
                        and all(obj.assets_file is serialized for obj in candidate)):
                    index = {}
                    for obj in candidate:
                        pid = obj.path_id
                        if type(pid) is not int or not pid or pid in index:
                            break
                        index[pid] = obj.type.name
                    else:
                        objects = index
                        self.readers[path] = {obj.path_id: obj for obj in candidate}
                        self.external_lists[path] = external_table(serialized)
            except Exception:
                pass  # Unreadable or unsupported file; never assume identity.
            self.cache[path] = objects
        return self.cache[path]

    def resolve(self, record, path_id):
        declared = record["path"]

        def unsupported(reason):
            return {"status": "unresolved_external", "reason": reason}
        if declared == "library/unity default resources":
            # Unity 2017 uses a virtual name and a reserved GUID for this file.
            # Never interpret the serialized path as a filesystem path.
            if record["type"] != 0 or record["guid"] != "00000000000000000e00000000000000":
                return unsupported("unverified_external_guid_or_type")
            parent = self.data / "Resources"
            path = parent / "unity default resources"
            try:
                if parent.is_symlink() or path.is_symlink():
                    return unsupported("unsafe_external_file")
                if not path.is_file():
                    return unsupported("missing_external_file")
                if path.resolve(strict=True) != path:
                    return unsupported("unsafe_external_file")
            except OSError:
                return unsupported("unsafe_external_file")
        else:
            if (not isinstance(declared, str)
                    or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.assets", declared, re.I)
                    or ".." in declared):
                return unsupported("unsupported_external_path")
            if record["type"] != 0 or record["guid"] != "0" * 32:
                return unsupported("unverified_external_guid_or_type")
            matches = self.entries.get(declared.casefold(), [])
            if len(matches) != 1:
                return unsupported("ambiguous_external_file" if matches else "missing_external_file")
            path = matches[0]
            try:
                if path.is_symlink() or not path.is_file() or path.resolve(strict=True).parent != self.data:
                    return unsupported("unsafe_external_file")
            except OSError:
                return unsupported("unsafe_external_file")
        objects = self._load(path)
        if objects is None:
            return unsupported("unverified_serialized_file")
        if path_id not in objects:
            return unsupported("missing_external_path_id")
        hit = {"target_file": path.name, "target_type": objects[path_id]}
        self.paths_by_name[path.name] = path
        self.targets[(path.name, path_id)] = {"path_id": path_id, **hit}
        return {"status": "resolved_external", **hit}


    def load_node(self, filename, pid):
        path = self.paths_by_name[filename]
        obj = self.readers[path][pid]
        kind = self.cache[path][pid]
        parser = getattr(obj, "parse_as_dict", None) or obj.read_typetree
        status = "decoded"
        try:
            tree = parser()
        except Exception:
            if kind != "MonoBehaviour":
                raise
            tree, status = script_header(obj), "script_header"
            if self.schemas is not None:
                try:
                    tree, keys = generate_script_payload(obj, tree, self.cache[path], self.external_lists[path],
                                                       self.readers[path], self, self.schemas)
                    if self.private_scalars is not None:
                        source=(filename,pid,kind)
                        self.private_scalars[source]=source_scalars(tree,keys)
                    if self.private_rgba is not None:
                        self.private_rgba[(filename,pid,kind)]=source_rgba(tree,keys)
                    status = "script_generated"
                except Exception:
                    pass  # Closure records header-only as incomplete.
        if not isinstance(tree, dict):
            raise ValueError("typetree did not return a dictionary")
        if kind == "Animator" and status == "decoded" and self.private_animators is not None:
            self.private_animators[filename,pid,kind] = {k: tree[k] for k in ANIMATOR_FIELDS if k in tree}
        refs = (resolve_reference(field, file_id, target, self.cache[path], self.external_lists[path], self)
                for field, file_id, target in pptrs(tree))
        result = {"type": kind, "status": status, "references": refs}
        if self.physics_only:
            wanted = TYPE_FIELDS.get(kind, set()) | COMMON_COMPONENT_FIELDS
            if kind in COLLIDERS:
                wanted |= COLLIDER_FIELDS
            if kind == "PhysicsMaterial2D":
                wanted |= {"friction", "bounciness", "m_Friction", "m_Bounciness"}
            result["fields"] = {key: plain(tree[key]) for key in sorted(wanted & tree.keys())}
        return result


def resolve_reference(field, file_id, path_id, objects, externals, resolver=None):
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
        if resolver is not None:
            result.update(resolver.resolve(externals[file_id - 1], path_id))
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


def script_header(obj):
    """Decode only a Unity 2017 native MonoBehaviour header, not script fields."""
    from UnityPy.enums import ClassIDType
    from UnityPy.helpers.Tpk import get_typetree_node

    # UnityPy has used both a four-number tuple and UnityVersion for this
    # field. The version serialized in the file must match the parser's
    # schema key; a tuple repr (or a lossy UnityVersion repr) is not its ABI.
    raw = getattr(obj.assets_file, "unity_version", None)
    version = obj.version
    parsed = (re.fullmatch(r"(2017)\.([0-9]{1,2})\.([0-9]{1,4})([abfp])([0-9]{1,4})", raw)
              if isinstance(raw, str) else None)
    if parsed:
        numbers = tuple(int(parsed[i]) for i in (1, 2, 3, 5))
        if isinstance(version, tuple):
            matches = parsed[4] == "f" and version == numbers and all(type(n) is int for n in version)
        else:
            matches = (
                (getattr(version, "major", None), getattr(version, "minor", None),
                 getattr(version, "build", None), getattr(version, "type_number", None)) == numbers
                and getattr(getattr(version, "type", None), "name", None) == parsed[4]
            )
    else:
        matches = False
    if not matches:
        raise ValueError("MonoBehaviour header ABI not audited")
    builtin = get_typetree_node(ClassIDType.MonoBehaviour, version)
    head = obj.read_typetree(nodes=builtin, check_read=False)
    if not isinstance(head, dict):
        raise ValueError("invalid MonoBehaviour header")
    for name in ("m_GameObject", "m_Script"):
        pointer = head.get(name)
        if not isinstance(pointer, dict) or any(type(pointer.get(k)) is not int
                                               for k in ("m_FileID", "m_PathID")):
            raise ValueError("MonoBehaviour header pointer could not be proved")
    return {k: head[k] for k in ("m_GameObject", "m_Script", "m_Enabled") if k in head}


def generate_script_payload(obj, header, types, externals, readers, resolver, schemas):
    pointer = header["m_Script"]
    ref = resolve_reference("/m_Script", pointer["m_FileID"], pointer["m_PathID"], types, externals, resolver)
    status = ref["status"]
    if status not in {"resolved_local", "resolved_external"} or ref.get("target_type") != "MonoScript":
        raise ScriptSchemaError("monoscript_reference_unverified")
    if status == "resolved_external":
        path = resolver.paths_by_name[ref["target_file"]]
        readers = resolver.readers[path]
    return schemas.decode(obj, readers[ref["path_id"]])


RELEASE_TRANSFORM_FIELDS=("m_GameObject","m_LocalRotation","m_LocalPosition","m_LocalScale","m_Children","m_Father")
RELEASE_RECT_FIELDS=("m_AnchorMin","m_AnchorMax","m_AnchoredPosition","m_SizeDelta","m_Pivot")
RELEASE_ROOT_ORDER_ABSENT="unity2017_release_not_serialized"


def proved_release_root_order_absence(obj,kind,tree):
    """A Unity 2017.4 release type tree does not carry the editor root ordinal."""
    import re
    try:
        from UnityPy.files.ObjectReader import ObjectReader
    except ImportError:
        return False

    version=getattr(obj.assets_file,"unity_version","")
    expected=RELEASE_TRANSFORM_FIELDS+(RELEASE_RECT_FIELDS if kind=="RectTransform" else ())
    if (not isinstance(obj,ObjectReader) or kind not in ("Transform","RectTransform") or
            not isinstance(version,str) or not re.fullmatch(r"2017\.4\.[0-9]+f[0-9]+",version)
            or obj.class_id!={"Transform":4,"RectTransform":224}[kind] or set(tree)!=set(expected)):
        return False
    try:
        schema=obj._get_typetree_node()
        return schema.m_Type==kind and tuple(child.m_Name for child in schema.m_Children)==expected
    except (AttributeError,ValueError,KeyError,ImportError):
        return False


def stage_graph(install: Path, selector: str, *, loader=None, resolve_externals=False, expand_externals=False,
                generate_script_fields=False, physics_only=False, verify_player_template=False,
                player_template_compiler=None, private_player_template=None, verify_solo_spawn=False,
                private_scene_scripts=None, private_boot_camera_render=None) -> dict:
    if (player_template_compiler or private_player_template or verify_solo_spawn) and not verify_player_template:
        raise StageIndexError("native player-template check needs the verified original prefab planner")
    if verify_player_template and not (physics_only and generate_script_fields):
        raise StageIndexError("player template needs verified physics links and generated script fields")
    if physics_only and not expand_externals:
        raise StageIndexError("--physics-links requires --expand-externals")
    if loader is None:
        try:
            import UnityPy
        except ImportError as exc:
            raise StageIndexError("UnityPy missing; install it with python -m pip install UnityPy") from exc
        loader = UnityPy.load
    data = data_directory(install)
    selection = select_scene(create_index(data, loader=loader), selector, require_level=True)
    level_path = data / selection["serialized_level"]
    if private_boot_camera_render is not None and (
            type(private_boot_camera_render) is not dict or private_boot_camera_render or level_path.name!="level0"):
        raise StageIndexError("expected an empty private camera sink for scene zero")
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
    schemas = ManagedScriptSchemas(data) if generate_script_fields else None
    private_scalars = {} if private_player_template is not None else None
    private_animators = {} if verify_player_template else None
    resolver = LocalExternalResolver(data, loader, schemas, physics_only, private_scalars, private_animators) if (
        resolve_externals or expand_externals or schemas or private_scene_scripts is not None) else None
    readers = {obj.path_id: obj for obj in objects}
    script_failures = Counter()
    for obj in sorted(objects, key=lambda item: item.path_id):
        kind = object_types[obj.path_id]
        node = {"path_id": obj.path_id, "type": kind, "status": "decoded", "fields": {}, "references": []}
        try:
            generated_keys = ()
            parser = getattr(obj, "parse_as_dict", None) or obj.read_typetree
            try:
                tree = parser()
            except Exception:
                if kind != "MonoBehaviour":
                    raise
                tree = script_header(obj)
                node["status"] = "script_header"
                if schemas is not None:
                    try:
                        decoded, keys = generate_script_payload(obj, tree, object_types, externals, readers,
                                                                resolver, schemas)
                        # Prove the values can be kept in the local graph before
                        # dropping the conservative header-only fallback.
                        plain({key: decoded[key] for key in keys})
                        tree, generated_keys = decoded, keys
                        node["status"] = "script_generated"
                        if private_scalars is not None:
                            source=(level_path.name,obj.path_id,kind)
                            private_scalars[source]=source_scalars(tree,keys)
                    except Exception as exc:
                        reason = str(exc) if isinstance(exc, ScriptSchemaError) else type(exc).__name__
                        script_failures[reason] += 1
            if not isinstance(tree, dict):
                raise ValueError("typetree did not return a dictionary")
            if (kind in ("Transform","RectTransform") and "m_RootOrder" not in tree and
                    proved_release_root_order_absence(obj,kind,tree)):
                node["root_order_storage"]=RELEASE_ROOT_ORDER_ABSENT
            if kind == "Animator" and node["status"] == "decoded" and private_animators is not None:
                private_animators[level_path.name,obj.path_id,kind] = {k: tree[k] for k in ANIMATOR_FIELDS if k in tree}
            refs = [resolve_reference(field, file_id, pid, object_types, externals, resolver)
                    for field, file_id, pid in pptrs(tree)]
            node["references"] = refs
            edge_status.update(ref["status"] for ref in refs)
            wanted = TYPE_FIELDS.get(kind, set()) | COMMON_COMPONENT_FIELDS | set(generated_keys)
            if kind in COLLIDERS:
                wanted |= COLLIDER_FIELDS
            if (level_path.name=="level1" and private_scene_scripts is not None and
                    kind in ("Canvas","CanvasGroup","CanvasRenderer")):
                # Only the private title materializer needs the complete
                # stock UI typetree, including its actual pointer fields.
                wanted=set(tree)
            node["fields"] = {key: plain(tree[key]) for key in sorted(wanted & tree.keys())}
            if kind=="Camera" and private_boot_camera_render is not None:
                from .cuphead_opening_camera_forest import render_words
                private_boot_camera_render[(level_path.name,obj.path_id)]=render_words(tree)
        except Exception as exc:
            node.update(status="typetree_error", error_type=type(exc).__name__)
        result.append(node)

    if private_scene_scripts is not None:
        # Bounded MonoScript-only read, never expand unrelated resources for
        # this identity lookup and never attach these rows to the public report.
        for node in result:
            if node["type"]!="MonoBehaviour":
                continue
            hits=[r for r in node["references"] if r["field"]=="/m_Script" and r.get("target_type")=="MonoScript"]
            if len(hits)!=1:
                continue
            edge=hits[0]
            pid=edge["path_id"]
            try:
                if edge["file_id"]==0 and edge["status"]=="resolved_local":
                    file=level_path.name
                    obj=readers[pid]
                elif edge["file_id"]>0 and edge["status"]=="resolved_external":
                    file=edge["target_file"]
                    obj=resolver.readers[resolver.paths_by_name[file]][pid]
                else:
                    continue
                key=(file,pid)
                if key not in private_scene_scripts:
                    tree=obj.read_typetree(check_read=True)
                    keys=("m_AssemblyName","m_Namespace","m_ClassName")
                    if obj.type.name=="MonoScript" and all(type(tree.get(k)) is str for k in keys):
                        private_scene_scripts[key]=tuple(tree[k] for k in keys)
            except Exception:
                pass  # Unreadable MonoScript is absent, not inferred.
    roots, issues = graph_relations(result)
    unresolved = sum(n for status, n in edge_status.items() if status not in {"null", "resolved_local", "resolved_external"})
    unresolved_reasons = Counter(
        reference.get("reason", reference["status"])
        for node in result for reference in node["references"]
        if reference["status"] not in {"null", "resolved_local", "resolved_external"}
    )
    failures = sum(node["status"] == "typetree_error" for node in result)
    headers = sum(node["status"] == "script_header" for node in result)
    closure = None
    if expand_externals:
        seeds = (ref for node in result for ref in node["references"] if ref["status"] == "resolved_external")
        closure = expand_stage_closure(seeds, resolver.load_node,
                                       include_target=PHYSICS_FRONTIER.__contains__ if physics_only else None)
    boot_contract = (prove_veggies_boot_contract(level_path.name, result, closure)
                     if physics_only and selection["scene_path"].endswith("/scene_level_veggies.unity") else None)
    physics_settings = None
    if physics_only:
        try:
            physics_settings = read_settings(data, loader=loader)
        except Exception as exc:
            physics_settings = {"status": "original_query_settings_unverified",
                                "reason": str(exc) if isinstance(exc, StageIndexError) else type(exc).__name__}
    parent_boot, parent_boot_status = None, None
    if physics_only:
        try:
            parent_boot = plan_parents(result)
            parent_boot_status = {"status": "verified_serialized_local_hierarchy",
                                  "nodes": len(parent_boot),
                                  "roots": sum(row["parent_index"] is None for row in parent_boot)}
        except ParentBootError as exc:
            parent_boot_status = {"status": str(exc)}
    anchor_pose = (summarize_veggies_anchor_pose(level_path.name, result, closure, parent_boot)
                   if physics_only and selection["build_index"] == 12 else None)
    if verify_player_template:
        def load_player_structure(file, pid, expected):
            # Lazy expansion only for authenticated structural references
            # from the player prefab, not every atlas or ambient scene asset.
            path = resolver.paths_by_name.get(file)
            if path is None or (resolver.cache.get(path) or {}).get(pid) != expected:
                return None
            try:
                node = resolver.load_node(file, pid)
                return {**node, "file": file, "path_id": pid, "references": list(node["references"])}
            except (KeyError, ValueError, TypeError, OSError) as exc:
                raise PlayerTemplateError("player_template_target_decode_failed:" + type(exc).__name__) from None

        def native_structure(plan):
            try:
                report = check_player_template_native(plan, player_template_compiler)
                try:
                    report["sprite_appearance"] = verify_sprite_appearance_arm11(plan, player_template_compiler)
                except Exception:
                    report["sprite_appearance"] = {"status": "unverified_arm11_sprite_appearance"}
                try:
                    report["animator_settings"] = verify_animator_settings_arm11(plan, player_template_compiler)
                except Exception:
                    report["animator_settings"] = {"status": "unverified_arm11_animator_settings"}
                return report
            except Exception as exc:
                return {"status": str(exc) if isinstance(exc, PlayerTemplateNativeError) else type(exc).__name__,
                        "covers_runtime_instantiation": False}

        player_graph={"scene": selection, "serialized_file": level_path.name,
                      "objects": result, "external_closure": closure}

        def solo_spawn_counts(plan):
            try:
                create, factory = read_raw_spawn_methods(data/"Managed"/"Assembly-CSharp.dll")
                scope = private_original_solo_spawn(player_graph,plan,create,factory,load_player_structure)
                return {"status":scope["status"],"verified_authored_axes":len(scope["authored_xy_binary32"]),
                        "requires_runtime_multiplayer_false":scope["requires_runtime_multiplayer_false"],
                        "covers_runtime_spawn":False,"covers_player_instantiation":False}
            except Exception as exc:
                return {"status":"original_solo_spawn_unverified",
                        "reason":str(exc) if isinstance(exc,OriginalSpawnError) else type(exc).__name__,
                        "covers_runtime_spawn":False,"covers_player_instantiation":False}

        template_summary = summarize_player_template(
            player_graph,
            load_player_structure,
            native_structure if player_template_compiler else None, private_output=private_player_template,
            source_spawn_check=solo_spawn_counts if verify_solo_spawn else None,
            private_scalar_sources=private_scalars, private_animator_sources=private_animators,
        )
    else:
        template_summary = None
    return {
        "schema": 1, "scene": selection, "serialized_file": level_path.name,
        **({"parent_boot_plan": parent_boot} if physics_only else {}),
        "external_files": externals, "objects": result, "transform_roots": roots,
        "external_targets": [resolver.targets[key] for key in sorted(resolver.targets)] if resolver else [],
        "graph_issues": issues, "external_closure": closure,
        "summary": {"object_count": len(result), "types": dict(sorted(Counter(object_types.values()).items())),
                    "reference_status": dict(sorted(edge_status.items())), "unresolved_references": unresolved,
                    "unresolved_reason_counts": dict(sorted(unresolved_reasons.items())),
                    "unexpanded_external_targets": (len(resolver.targets) if resolver else 0)
                    if not closure else closure["queued_unexpanded"],
                    "externals_walked": None if closure is None else len(closure["nodes"]),
                    "external_issue_counts": None if closure is None else closure["issue_counts"],
                    **({"physics_frontier": {
                        "external_types": dict(sorted(Counter(row["type"] for row in closure["nodes"]).items())),
                        "excluded_reference_types": closure["excluded_reference_types"],
                        "selected_frontier_complete": closure["selected_frontier_complete"],
                        "original_boot_contract": boot_contract,
                        "collider_owner_evidence": collision_owner_summary(level_path.name, result, closure),
                        "original_query_settings": physics_settings,
                        "original_parent_boot": parent_boot_status,
                        "original_collider_anchor_pose": anchor_pose,
                        **({"original_player_template_structure": template_summary} if verify_player_template else {}),
                    }} if physics_only else {}),
                    "typetree_errors": failures, "script_header_only": headers,
                    "script_generated": sum(node["status"] == "script_generated" for node in result),
                    "script_generation_issue_counts": dict(sorted(script_failures.items())),
                    "local_closed": (
                        failures == 0 and headers == 0 and not issues and
                        all(status in {"null", "resolved_local", "unresolved_external", "resolved_external"} for status in edge_status)
                    ), "fully_closed": (unresolved == 0 and failures == 0 and headers == 0 and not issues
                                        and (closure["complete"] if closure else not (resolver and resolver.targets)))},
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installation", type=Path, help="Cuphead install folder or Cuphead_Data")
    parser.add_argument("--scene", required=True, help="exact Unity scene path or build index")
    parser.add_argument("--summary-only", action="store_true",
                        help="omit object details and external paths for CI reporting")
    parser.add_argument("--resolve-externals", action="store_true",
                        help="check exact local .assets file references without expanding their graph")
    parser.add_argument("--expand-externals", action="store_true",
                        help="walk verified local external references with explicit depth/budget failures")
    parser.add_argument("--execute-arm11-parent-plan", metavar="COMPILER",
                        help="run the verified serialized local parent plan through an ARM11 registry fixture")
    parser.add_argument("--physics-links", action="store_true",
                        help="select the original collision/prefab object frontier, not full-scene closure")
    parser.add_argument("--generate-script-fields", action="store_true",
                        help="recover stripped Unity 2017 MonoBehaviour schemas from the local Managed DLLs")
    parser.add_argument("--verify-player-template", action="store_true",
                        help="validate the original player prefab structural closure; report safe counts only")
    parser.add_argument("--verify-original-solo-spawn", action="store_true",
                        help="verify the authored on-foot spawn and original factory branch; counts only")
    parser.add_argument("--execute-arm11-player-template", metavar="COMPILER",
                        help="test the verified private prefab structure with ARM11 fixture wrappers")
    parser.add_argument("--private-player-template-json", type=Path,
                        help="save the verified plan to a new private local file, never stdout")
    parser.add_argument("--private-bounds-json", type=Path,
                        help="write verified original level12 bounds inputs to a new local file, not stdout")
    parser.add_argument("--require-closed", action="store_true",
                        help="fail if any dependency, object or hierarchy is unproven")
    args = parser.parse_args(argv)
    if args.execute_arm11_parent_plan and not args.physics_links:
        parser.error("--execute-arm11-parent-plan requires --physics-links")
    if args.private_bounds_json and not (args.physics_links and args.generate_script_fields):
        parser.error("--private-bounds-json requires --physics-links and --generate-script-fields")
    try:
        graph = stage_graph(args.installation, args.scene, resolve_externals=args.resolve_externals,
                            expand_externals=args.expand_externals, generate_script_fields=args.generate_script_fields,
                            physics_only=args.physics_links, verify_player_template=args.verify_player_template,
                            player_template_compiler=args.execute_arm11_player_template,
                            private_player_template=args.private_player_template_json,
                            verify_solo_spawn=args.verify_original_solo_spawn)
    except (OSError, StageIndexError) as exc:
        print(f"stage graph: {exc}", file=sys.stderr)
        return 1
    if args.execute_arm11_parent_plan:
        result = graph["summary"]["physics_frontier"]["original_parent_boot"]
        try:
            rows = graph["parent_boot_plan"]
            if rows is None:
                raise ParentBootError("unverified_original_parent_plan")
            try:
                flags = plan_active_self(rows, graph["objects"])
            except ParentBootError as exc:
                flags = None
                result["original_activity"] = {"status": str(exc)}
            result["arm11"] = check_parent_boot(rows, args.execute_arm11_parent_plan, flags)
        except Exception as exc:
            result["arm11"] = {"status": str(exc) if isinstance(exc, ParentBootError) else type(exc).__name__}
    if args.private_bounds_json:
        record = (extract_private_veggies_bounds(graph["serialized_file"], graph["objects"], graph["external_closure"])
                  if graph["scene"]["build_index"] == 12 else None)
        if record is None:
            print("stage graph: original Veggies bounds inputs could not be verified", file=sys.stderr)
            return 1
        try:
            with args.private_bounds_json.open("x", encoding="utf-8") as local:
                json.dump(record, local, allow_nan=False)
        except OSError as exc:
            print(f"stage graph: private bounds output {type(exc).__name__}", file=sys.stderr)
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
