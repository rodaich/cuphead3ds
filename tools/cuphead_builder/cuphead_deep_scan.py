#!/usr/bin/env python3
"""Deep Cuphead Unity and managed-code inventory for native runtime reconstruction.

This module indexes every UnityPy-readable serialized container (not just AssetBundles)
and extracts .NET metadata plus CIL method bodies from managed assemblies.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
from collections import Counter

try:
    import UnityPy
except ImportError:
    UnityPy = None
try:
    import dnfile
except ImportError:
    dnfile = None
try:
    from dncil.cil.body import CilMethodBody
    from dncil.cil.body.reader import CilMethodBodyReaderBase
    from dncil.clr.token import StringToken, Token
except ImportError:
    CilMethodBody = None
    CilMethodBodyReaderBase = object
    StringToken = ()
    Token = ()


CONTAINER_NAMES = {"globalgamemanagers", "globalgamemanagers.assets", "maindata"}
CONTAINER_SUFFIXES = {".assets", ".asset", ".unity", ".prefab", ".bundle", ".unity3d"}
LEVEL_RE = re.compile(r"level\d+$", re.I)
SHARED_RE = re.compile(r"sharedassets\d+\.assets$", re.I)
SCENE_TYPES = {
    "GameObject", "Transform", "RectTransform", "MonoBehaviour", "MonoScript",
    "PrefabInstance", "SceneAsset", "Animator", "AnimatorController",
    "AnimationClip", "Animation", "RuntimeAnimatorController", "SpriteRenderer",
    "MeshRenderer", "SkinnedMeshRenderer", "MeshFilter", "Camera",
    "Rigidbody", "Rigidbody2D", "BoxCollider", "BoxCollider2D",
    "CircleCollider2D", "CapsuleCollider2D", "PolygonCollider2D",
    "Tilemap", "TilemapRenderer", "Canvas", "CanvasRenderer",
    "RectTransform", "ParticleSystem", "AudioSource", "AudioListener",
    "Light", "SortingGroup", "ScriptableObject", "Texture2D", "Sprite",
    "SpriteAtlas", "AudioClip", "TextAsset", "Font", "Material", "Mesh",
    "Shader", "VideoClip"
}


def _sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def discover_unity_containers(data_root: pathlib.Path, asset_root: pathlib.Path):
    """Find Unity serialized files outside AssetBundles as well as every bundle."""
    found = {p.resolve() for p in asset_root.rglob("*") if p.is_file()}
    for p in data_root.rglob("*"):
        if not p.is_file():
            continue
        if asset_root.resolve() == p.resolve() or asset_root.resolve() in p.resolve().parents:
            continue
        name = p.name.lower()
        suffix = p.suffix.lower()
        if suffix in CONTAINER_SUFFIXES or name in CONTAINER_NAMES or LEVEL_RE.fullmatch(name) or SHARED_RE.fullmatch(name):
            found.add(p.resolve())
    return sorted(found)


def _name(obj, data):
    for value in (
        getattr(obj, "peek_name", lambda: None)(),
        getattr(data, "m_Name", None),
        getattr(data, "name", None),
    ):
        if value:
            return str(value)
    return ""


def _typetree(obj):
    for method_name in ("read_typetree", "parse_as_dict"):
        method = getattr(obj, method_name, None)
        if callable(method):
            try:
                value = method()
                if isinstance(value, dict):
                    return value
            except Exception:
                pass
    return {}


def _collect_refs(value, output, field="$", depth=0):
    if depth > 24:
        return
    if isinstance(value, dict):
        if "m_FileID" in value and "m_PathID" in value:
            try:
                output.append({
                    "field": field,
                    "file_id": int(value.get("m_FileID", 0)),
                    "path_id": int(value.get("m_PathID", 0)),
                })
            except (TypeError, ValueError):
                pass
        for key, child in value.items():
            _collect_refs(child, output, field + "." + str(key), depth + 1)
    elif isinstance(value, (list, tuple)):
        for index, child in enumerate(value):
            _collect_refs(child, output, "{}[{}]".format(field, index), depth + 1)


def _json_safe(value):
    if isinstance(value, dict):
        return {str(key): _json_safe(child) for key, child in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(child) for child in value]
    if isinstance(value, (bytes, bytearray, memoryview)):
        raw = bytes(value)
        return {"__binary_length__": len(raw), "__sha256__": hashlib.sha256(raw).hexdigest()}
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def scan_unity_containers(data_root: pathlib.Path, asset_root: pathlib.Path, output_dir: pathlib.Path | None = None):
    if UnityPy is None:
        raise RuntimeError("UnityPy missing; install with: py -m pip install UnityPy")
    paths = discover_unity_containers(data_root, asset_root)
    typetree_path = output_dir / "CUPHEAD-UNITY-TYPETREES.jsonl" if output_dir is not None else None
    typetree_stream = typetree_path.open("w", encoding="utf-8") if typetree_path is not None else None
    records, errors, containers = [], [], []
    type_counts, source_counts = Counter(), Counter()
    scene_graph = {"gameobjects": [], "transforms": [], "script_components": [], "prefabs": []}
    for index, path in enumerate(paths, 1):
        try:
            relative = str(path.relative_to(data_root.parent))
        except ValueError:
            relative = str(path)
        source_kind = "assetbundle" if asset_root.resolve() in path.parents else "serialized_file"
        try:
            environment = UnityPy.load(str(path))
        except Exception as exc:
            errors.append({"file": relative, "stage": "container_load", "error": str(exc)[:500]})
            containers.append({"path": relative, "size": path.stat().st_size, "objects": 0, "load_error": str(exc)[:250]})
            continue
        local_count = 0
        samples = []
        for obj in environment.objects:
            typ = getattr(getattr(obj, "type", None), "name", "Unknown")
            path_id = int(getattr(obj, "path_id", 0) or 0)
            assets_file = getattr(obj, "assets_file", None)
            serialized_name = str(getattr(assets_file, "name", "") or "")
            read_error = None
            try:
                data = obj.read()
            except Exception as exc:
                data = None
                read_error = str(exc)[:400]
            try:
                tree = _typetree(obj)
                name = _name(obj, data)
                refs = []
                _collect_refs(tree, refs)
                fields = {}
                for key, value in tree.items():
                    if key in {
                        "m_Name", "m_Tag", "m_Layer", "m_IsActive", "m_Enabled",
                        "m_ClassName", "m_Namespace", "m_AssemblyName", "m_Width",
                        "m_Height", "m_Length", "m_Frequency", "m_Channels",
                        "m_SampleRate", "m_LocalPosition", "m_LocalRotation",
                        "m_LocalScale", "m_AnchoredPosition", "m_SizeDelta",
                        "m_Active", "m_Trigger", "m_GravityScale", "m_BodyType",
                        "m_SortingLayerID", "m_SortingOrder", "m_Orthographic",
                        "m_OrthographicSize", "m_Sprite", "m_Mesh", "m_Material",
                        "m_Controller", "m_Clip", "m_Time", "m_Speed",
                    }:
                        if isinstance(value, (str, int, float, bool)) or value is None:
                            fields[key] = value
                if typ == "MonoBehaviour":
                    script = tree.get("m_Script", {})
                    if isinstance(script, dict):
                        fields["script_path_id"] = script.get("m_PathID", 0)
                        fields["script_file_id"] = script.get("m_FileID", 0)
                        file_id = fields["script_file_id"]
                        externals = getattr(assets_file, "externals", ()) or ()
                        if type(file_id) is int and 1 <= file_id <= len(externals):
                            fields["script_external_path"] = str(
                                getattr(externals[file_id - 1], "path", "") or "")
                record = {
                    "container": path.name,
                    "container_path": relative,
                    "source_kind": source_kind,
                    "serialized_file": serialized_name,
                    "path_id": path_id,
                    "type": typ,
                    "name": name,
                    "fields": fields,
                    "reference_count": len(refs),
                    "references": refs[:1000],
                    "read_status": "ok" if read_error is None else "read_error",
                    "read_error": read_error,
                }
                records.append(record)
                if typetree_stream is not None:
                    typetree_stream.write(json.dumps({
                        "container_path": relative, "serialized_file": serialized_name,
                        "path_id": path_id, "type": typ, "name": name, "typetree": _json_safe(tree),
                    }, ensure_ascii=False, default=str) + "\n")
                if read_error:
                    errors.append({"file": relative, "path_id": path_id, "type": typ, "stage": "object_read", "error": read_error})
                local_count += 1
                samples.append(name)
                type_counts[typ] += 1
                source_counts[source_kind] += 1
                if typ == "GameObject":
                    scene_graph["gameobjects"].append({
                        "container_path": relative, "serialized_file": serialized_name,
                        "path_id": path_id, "name": name,
                        "active": fields.get("m_IsActive"), "references": refs[:500],
                    })
                elif typ in ("Transform", "RectTransform"):
                    scene_graph["transforms"].append({
                        "container_path": relative, "path_id": path_id, "name": name,
                        "references": refs[:500],
                        "local_position": fields.get("m_LocalPosition"),
                        "local_rotation": fields.get("m_LocalRotation"),
                        "local_scale": fields.get("m_LocalScale"),
                    })
                elif typ == "MonoBehaviour":
                    scene_graph["script_components"].append({
                        "container_path": relative, "path_id": path_id,
                        "serialized_file": serialized_name,
                        "script_external_path": fields.get("script_external_path"),
                        "script_file_id": fields.get("script_file_id"),
                        "script_path_id": fields.get("script_path_id"),
                        "references": refs[:500],
                    })
                elif typ == "PrefabInstance":
                    scene_graph["prefabs"].append({
                        "container_path": relative, "path_id": path_id, "name": name,
                        "references": refs[:500],
                    })
            except Exception as exc:
                errors.append({
                    "file": relative, "path_id": path_id, "type": typ,
                    "stage": "object_read", "error": str(exc)[:400],
                })
        containers.append({
            "path": relative, "size": path.stat().st_size, "objects": local_count,
            "name_samples": samples[:40], "source_kind": source_kind,
        })
        if index % 25 == 0:
            print("[deep unity] {}/{} containers; {} objects".format(index, len(paths), len(records)), flush=True)
    if typetree_stream is not None:
        typetree_stream.close()
    return {
        "typetree_dump": typetree_path.name if typetree_path is not None else None,
        "objects": records,
        "errors": errors,
        "containers": containers,
        "type_counts": dict(type_counts),
        "source_counts": dict(source_counts),
        "scene_graph": scene_graph,
        "container_count": len(paths),
        "bundle_count": sum(1 for item in containers if item.get("source_kind") == "assetbundle"),
    }


class _DnfileMethodBodyReader(CilMethodBodyReaderBase):
    """dncil reader backed by a dnfile PE image."""
    def __init__(self, pe, method_row):
        self.pe = pe
        self.offset = pe.get_offset_from_rva(method_row.Rva)

    def read(self, size):
        data = self.pe.get_data(self.pe.get_rva_from_offset(self.offset), size)
        self.offset += len(data)
        return data

    def tell(self):
        return self.offset

    def seek(self, offset):
        self.offset = offset
        return self.offset


def _row_name(value):
    try:
        return str(value)
    except Exception:
        return ""


def member_identity(row):
    parent = getattr(row, "Class", None)
    parent_row = getattr(parent, "row", None)
    sig = getattr(getattr(row, "Signature", None), "value", None)
    scope = getattr(parent_row, "ResolutionScope", None)
    data = {}
    if sig is not None:
        data["signature_hex"] = bytes(sig).hex()
    scope_row = getattr(scope, "row", None)
    if (getattr(getattr(parent, "table", None), "name", None) == "TypeRef"
            and getattr(getattr(scope, "table", None), "name", None) == "AssemblyRef"
            and scope_row is not None):
        ns = _row_name(getattr(parent_row, "TypeNamespace", ""))
        name = _row_name(getattr(parent_row, "TypeName", ""))
        data["scope_assembly"] = _row_name(getattr(scope_row, "Name", ""))
        key = getattr(getattr(scope_row, "PublicKey", None), "value", None)
        # MethodSpec delegates to this helper. Retain the exact raw AssemblyRef
        # identity here as MemberRef/closed TypeSpec extraction already does.
        # The nil key on a resolved AssemblyRef is an observed unsigned scope,
        # not evidence of scope when the AssemblyRef row itself is unresolved.
        data["scope_public_key_token"] = bytes(key).hex() if key is not None else ""
        data["declaring_symbol"] = (ns + "." + name).strip(".") + "::" + _row_name(getattr(row, "Name", ""))
    return data


def closed_generic_owner(pe, row):
    parent = getattr(row, "Class", None)
    if getattr(getattr(parent, "table", None), "name", None) != "TypeSpec":
        return {}
    spec = getattr(getattr(getattr(parent, "row", None), "Signature", None), "value", None)
    if spec is None:
        return {}
    blob = bytes(spec)
    if len(blob) < 5 or blob[:2] not in (b"\x15\x12", b"\x15\x11"):
        return {}
    value = blob[2]
    if value < 0x80:
        coded = value
    elif value < 0xC0:
        coded = ((value & 0x3F) << 8) | blob[3]
    elif value < 0xE0 and len(blob) >= 7:
        coded = ((value & 0x1F) << 24) | int.from_bytes(blob[3:6], "big")
    else:
        return {}
    typeref = getattr(pe.net.mdtables, "TypeRef", None)
    index = coded >> 2
    if coded & 3 != 1 or typeref is None or index <= 0 or index > len(typeref.rows):
        return {}
    generic = typeref.rows[index - 1]
    scope = getattr(generic, "ResolutionScope", None)
    if getattr(getattr(scope, "table", None), "name", None) != "AssemblyRef":
        return {}
    lib = getattr(scope, "row", None)
    key = getattr(getattr(lib, "PublicKey", None), "value", None)
    ns = _row_name(getattr(generic, "TypeNamespace", ""))
    name = _row_name(getattr(generic, "TypeName", ""))
    return {"scope_assembly": _row_name(getattr(lib, "Name", "")),
            "scope_public_key_token": bytes(key).hex() if key is not None else "",
            "declaring_symbol": (ns + "." + name).strip(".") + "::" + _row_name(getattr(row, "Name", "")),
            "owner_type_spec_hex": blob.hex()}


def _resolve_il_operand(pe, operand, method_owners=None, field_owners=None, field_type_tokens=None):
    if StringToken and isinstance(operand, StringToken):
        try:
            item = pe.net.user_strings.get(operand.rid)
            if item is not None and getattr(item, "value", None) is not None:
                return {"kind": "string", "value": str(item.value)}
        except Exception:
            pass
    table_index = getattr(operand, "table", None)
    rid = getattr(operand, "rid", None)
    if table_index is not None and rid is not None:
        table_names = {
            1: "TypeRef", 2: "TypeDef", 4: "Field", 6: "MethodDef",
            10: "MemberRef", 27: "TypeSpec", 43: "MethodSpec",
        }
        table_name = table_names.get(int(table_index), "Unknown")
        try:
            table = getattr(pe.net.mdtables, table_name, None)
            row = table.rows[int(rid) - 1] if table is not None else None
        except Exception:
            row = None
        if row is not None:
            symbol = ""
            if table_name in ("TypeRef", "TypeDef"):
                symbol = (str(getattr(row, "TypeNamespace", "") or "") + "." +
                          str(getattr(row, "TypeName", "") or "")).strip(".")
            elif table_name == "MethodDef":
                symbol = (method_owners or {}).get(int(rid), "<unresolved-type>") + "::" + str(getattr(row, "Name", ""))
            elif table_name == "Field":
                symbol = (field_owners or {}).get(int(rid), "<unresolved-type>") + "::" + str(getattr(row, "Name", ""))
            elif table_name == "MemberRef":
                parent = getattr(row, "Class", None)
                parent_row = getattr(parent, "row", None)
                if parent_row is not None:
                    parent_name = (str(getattr(parent_row, "TypeNamespace", "") or "") + "." +
                                   str(getattr(parent_row, "TypeName", "") or "")).strip(".")
                    if not parent_name and getattr(parent_row, "Name", None):
                        parent_name = str(parent_row.Name)
                else:
                    parent_name = "<unresolved-parent>"
                symbol = parent_name + "::" + str(getattr(row, "Name", ""))
            elif table_name == "MethodSpec":
                target = getattr(getattr(row, "Method", None), "row", None)
                symbol = str(getattr(target, "Name", target or ""))
            elif table_name == "TypeSpec":
                signature = getattr(getattr(row, "Signature", None), "value", b"")
                symbol = "typespec:" + (bytes(signature).hex() if signature else "")
            record = {"kind": "metadata_token", "table": table_name, "rid": int(rid), "symbol": symbol}
            if table_name == "MemberRef":
                member_sig = getattr(getattr(row, "Signature", None), "value", None)
                if member_sig is not None:
                    record["signature_hex"] = bytes(member_sig).hex()
                record.update(closed_generic_owner(pe, row))
                parent = getattr(row, "Class", None)
                parent_row = getattr(parent, "row", None)
                if getattr(getattr(parent, "table", None), "name", None) == "TypeRef":
                    scope = getattr(parent_row, "ResolutionScope", None)
                    if getattr(getattr(scope, "table", None), "name", None) == "AssemblyRef":
                        scope_row = getattr(scope, "row", None)
                        record["scope_assembly"] = _row_name(getattr(scope_row, "Name", ""))
                        key = getattr(getattr(scope_row, "PublicKey", None), "value", None)
                        if key is not None:
                            record["scope_public_key_token"] = bytes(key).hex()
            if table_name == "MethodSpec":
                link = getattr(row, "Method", None)
                inst = getattr(getattr(row, "Instantiation", None), "value", None)
                if inst is not None:
                    record["instantiation_hex"] = bytes(inst).hex()
                if getattr(getattr(link, "table", None), "name", None) == "MemberRef":
                    record.update(member_identity(getattr(link, "row", None)))
            if table_name == "Field" and int(rid) in (field_type_tokens or {}):
                record["declaring_type_token"] = field_type_tokens[int(rid)]
            return record
    if operand is None or isinstance(operand, (int, float, bool)):
        return operand
    if isinstance(operand, (list, tuple)):
        return [str(value) for value in operand]
    return str(operand)


def scan_managed_assemblies(folder: pathlib.Path, output_dir: pathlib.Path, *, assembly_filename=None):
    """Extract metadata and CIL JSONL, optionally from one exact direct child."""
    result = {
        "dnfile_available": dnfile is not None,
        "dncil_available": CilMethodBody is not None,
        "assemblies": [], "classes": [], "type_references": [], "method_count": 0,
        "methods_with_il": 0, "methods_without_body": 0,
        "method_body_errors": [], "errors": [],
        "il_dump": "CUPHEAD-MANAGED-METHODS.jsonl",
    }
    il_path = output_dir / result["il_dump"]
    if not folder.is_dir():
        result["errors"].append({"folder": str(folder), "error": "Managed directory not found"})
        return result
    if assembly_filename is None:
        assembly_paths=sorted(folder.rglob("*.dll"))
    else:
        if (not isinstance(assembly_filename,str) or "/" in assembly_filename or
            "\\" in assembly_filename or pathlib.PurePath(assembly_filename).suffix!=".dll" or
            pathlib.PureWindowsPath(assembly_filename).drive):
            raise ValueError("expected an exact managed assembly filename")
        candidate=folder/assembly_filename
        if not candidate.is_file() or candidate.is_symlink():
            result["errors"].append({"error":"Selected managed assembly is unavailable"})
            return result
        assembly_paths=(candidate,)
    with il_path.open("w", encoding="utf-8") as il_file:
        for assembly_path in assembly_paths:
            item = {
                "file": str(assembly_path.relative_to(folder)),
                "size": assembly_path.stat().st_size,
                "sha256": _sha256(assembly_path),
                "is_dotnet": False,
                "types": 0, "methods": 0, "methods_with_il": 0,
            }
            result["assemblies"].append(item)
            if dnfile is None:
                continue
            try:
                pe = dnfile.dnPE(str(assembly_path))
                net = getattr(pe, "net", None)
                if net is None or getattr(net, "mdtables", None) is None:
                    continue
                item["is_dotnet"] = True
                refs = getattr(net.mdtables, "TypeRef", None)
                if refs is not None:
                    for rid, ref in enumerate(refs.rows, 1):
                        scope = getattr(ref, "ResolutionScope", None)
                        if getattr(getattr(scope, "table", None), "name", None) != "AssemblyRef":
                            continue
                        ns = _row_name(getattr(ref, "TypeNamespace", ""))
                        name = _row_name(getattr(ref, "TypeName", ""))
                        scope_key = getattr(getattr(getattr(scope, "row", None), "PublicKey", None), "value", None)
                        result["type_references"].append({
                            "assembly": item["file"], "metadata_token": f"0x{0x01000000|rid:08x}",
                            "full_name": (ns + "." + name).strip("."),
                            "scope_assembly": _row_name(getattr(getattr(scope,"row",None),"Name","")),
                            "scope_public_key_token": bytes(scope_key).hex() if scope_key is not None else "",
                        })
                typedef_table = getattr(net.mdtables, "TypeDef", None)
                method_table = getattr(net.mdtables, "MethodDef", None)
                if typedef_table is None or method_table is None:
                    continue
                owners = {}
                field_owners = {}
                method_type_tokens = {}
                field_type_tokens = {}
                field_table = getattr(net.mdtables, "Field", None)
                field_row_rids = {id(row): index for index, row in enumerate(field_table.rows, 1)} if field_table is not None else {}
                for type_rid, type_row in enumerate(typedef_table.rows, 1):
                    namespace = _row_name(getattr(type_row, "TypeNamespace", ""))
                    type_name = _row_name(getattr(type_row, "TypeName", ""))
                    if not type_name or type_name == "<Module>":
                        continue
                    full_name = (namespace + "." + type_name).strip(".")
                    type_token = f"0x{0x02000000 | type_rid:08x}"
                    method_rows, field_names, field_metadata = [], [], []
                    try:
                        for entry in type_row.MethodList:
                            method_row = getattr(entry, "row", entry)
                            owners[id(method_row)] = full_name
                            method_type_tokens[id(method_row)] = type_token
                            method_rows.append(method_row)
                    except Exception:
                        pass
                    try:
                        for entry in type_row.FieldList:
                            field_row = getattr(entry, "row", entry)
                            field_owners[id(field_row)] = full_name
                            field_type_tokens[id(field_row)] = type_token
                            field_name = _row_name(getattr(field_row, "Name", ""))
                            field_names.append(field_name)
                            field_signature = getattr(getattr(field_row, "Signature", None), "value", b"")
                            field_rid = field_row_rids.get(id(field_row))
                            flags = getattr(field_row, "Flags", None)
                            field_metadata.append({
                                "name": field_name,
                                "static": bool(getattr(flags, "fdStatic", False)),
                                "runtime_special_name": bool(getattr(flags, "fdRTSpecialName", False)),
                                "metadata_token": f"0x{0x04000000 | field_rid:08x}" if field_rid else None,
                                "signature_hex": bytes(field_signature).hex() if field_signature is not None else "",
                                "flags": str(getattr(field_row, "Flags", "")),
                            })
                    except Exception:
                        pass
                    extends = getattr(type_row, "Extends", None)
                    base_row = getattr(extends, "row", None)
                    base_rid = getattr(extends, "row_index", None)
                    base_token = None
                    if getattr(getattr(extends, "table", None), "name", None) == "TypeDef" and base_rid:
                        base_token = f"0x{0x02000000 | base_rid:08x}"
                    base_name = _row_name(getattr(base_row, "TypeName", ""))
                    base_namespace = _row_name(getattr(base_row, "TypeNamespace", ""))
                    type_flags = getattr(type_row, "Flags", None)
                    layout_kind = ("sequential" if getattr(type_flags, "tdSequentialLayout", False)
                                   else "explicit" if getattr(type_flags, "tdExplicitLayout", False)
                                   else "auto")
                    type_record = {
                        "layout_kind": layout_kind,
                        "assembly": item["file"], "namespace": namespace,
                        "metadata_token": type_token,
                        "base_type": (base_namespace + "." + base_name).strip(".") if base_name else None,
                        "base_type_token": base_token,
                        "name": type_name, "full_name": full_name,
                        "fields": field_names, "field_metadata": field_metadata,
                        "methods": [_row_name(getattr(m, "Name", "")) for m in method_rows],
                    }
                    result["classes"].append(type_record)
                    item["types"] += 1
                method_row_rids = {id(row): index for index, row in enumerate(method_table.rows, 1)}
                method_owners = {method_row_rids[key]: value for key, value in owners.items() if key in method_row_rids}
                field_owner_rids = {field_row_rids[key]: value for key, value in field_owners.items() if key in field_row_rids}
                field_type_rids = {field_row_rids[key]: value for key, value in field_type_tokens.items() if key in field_row_rids}
                for method_row in method_table.rows:
                    method_name = _row_name(getattr(method_row, "Name", ""))
                    owner = owners.get(id(method_row), "<unresolved-type>")
                    rva = int(getattr(method_row, "Rva", 0) or 0)
                    result["method_count"] += 1
                    item["methods"] += 1
                    method_rid = method_row_rids.get(id(method_row), 0)
                    method_flags = getattr(method_row, "Flags", None)
                    method_impl_flags = getattr(method_row, "ImplFlags", None)
                    method_record = {
                        "assembly": item["file"], "assembly_sha256": item["sha256"],
                        "type": owner, "name": method_name,
                        "declaring_type_token": method_type_tokens.get(id(method_row)),
                        "metadata_token": "0x{:08x}".format(0x06000000 | method_rid),
                        "metadata_rid": method_rid,
                        "rva": rva, "signature_hex": "",
                        "method_flags": str(method_flags or ""),
                        "is_virtual": getattr(method_flags, "mdVirtual", None),
                        "is_static": getattr(method_flags, "mdStatic", None),
                        "implementation_flags": str(method_impl_flags or ""),
                        "instructions": [], "exception_handlers": [],
                        "body_status": "no_body",
                    }
                    try:
                        signature = getattr(method_row, "Signature", None)
                        raw_sig = getattr(signature, "value", signature)
                        if raw_sig is not None:
                            method_record["signature_hex"] = bytes(raw_sig).hex()
                    except Exception:
                        pass
                    if rva and CilMethodBody is not None:
                        try:
                            flags = getattr(method_row, "Flags", None)
                            impl = getattr(method_row, "ImplFlags", None)
                            if (impl is not None and not getattr(impl, "miIL", True)) or (
                                flags is not None and (getattr(flags, "mdAbstract", False) or getattr(flags, "mdPinvokeImpl", False))
                            ):
                                method_record["body_status"] = "native_or_abstract"
                            else:
                                body = CilMethodBody(_DnfileMethodBodyReader(pe, method_row))
                                method_record["init_locals"] = bool(body.flags.InitLocals)
                                local_token = body.local_var_sig_tok
                                if local_token is None:
                                    method_record["local_signature_hex"] = ""
                                elif local_token.table == 0x11:
                                    table = getattr(net.mdtables, "StandAloneSig", None)
                                    if table is not None and 0 < local_token.rid <= len(table.rows):
                                        local_row = table.rows[local_token.rid - 1]
                                        blob = getattr(getattr(local_row, "Signature", None), "value", None)
                                        if blob is not None:
                                            method_record["local_signature_hex"] = bytes(blob).hex()
                                method_record["body_status"] = "decoded" if body.instructions else "empty"
                                method_record["instructions"] = [
                                    {
                                        "offset": int(insn.offset),
                                        "opcode": str(getattr(insn, "mnemonic", getattr(insn, "opcode", ""))),
                                        "operand": _resolve_il_operand(pe, getattr(insn, "operand", None), method_owners, field_owner_rids, field_type_rids),
                                        "bytes": (bytes(insn.opcode_bytes) + bytes(insn.operand_bytes)).hex() if hasattr(insn, "opcode_bytes") and hasattr(insn, "operand_bytes") else bytes(insn.get_bytes()).hex(),
                                    }
                                    for insn in body.instructions
                                ]
                                method_record["exception_handlers"] = [
                                    {
                                        "handler_type": str(getattr(handler, "exception_type", "")),
                                        "try_start": int(getattr(handler, "try_start", 0)),
                                        "try_end": int(getattr(handler, "try_end", 0)),
                                        "handler_start": int(getattr(handler, "handler_start", 0)),
                                        "handler_end": int(getattr(handler, "handler_end", 0)),
                                    }
                                    for handler in getattr(body, "exception_handlers", [])
                                ]
                                if body.instructions:
                                    result["methods_with_il"] += 1
                                    item["methods_with_il"] += 1
                                else:
                                    result["methods_without_body"] += 1
                        except Exception as exc:
                            method_record["body_status"] = "decode_error"
                            method_record["decode_error"] = str(exc)[:300]
                            result["method_body_errors"].append({
                                "assembly": item["file"], "type": owner,
                                "method": method_name, "rva": rva,
                                "error": str(exc)[:300],
                            })
                    else:
                        result["methods_without_body"] += 1
                        if rva and CilMethodBody is None:
                            method_record["body_status"] = "dncil_missing"
                    il_file.write(json.dumps(method_record, ensure_ascii=False) + "\n")
            except Exception as exc:
                result["errors"].append({"file": item["file"], "error": str(exc)[:500]})
    result["class_count"] = len(result["classes"])
    result["assembly_count"] = len(result["assemblies"])
    result["il_dump_bytes"] = il_path.stat().st_size if il_path.exists() else 0
    return result
