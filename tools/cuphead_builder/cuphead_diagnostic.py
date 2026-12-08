#!/usr/bin/env python3
"""Deep, read-only diagnostic of a local Cuphead Unity installation.

Writes CUPHEAD-MASTER-DIAGNOSTIC.json plus object-inventory.jsonl and
file-inventory.csv. It never modifies the game installation.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import os
import pathlib
import struct
import sys
import time
import traceback
import zipfile

try:
    import UnityPy
except ImportError:
    raise SystemExit("UnityPy is required: py -m pip install UnityPy")


BUNDLE_SUFFIXES = {".assets", ".bundle", ".assetbundle", ".sharedassets"}
KNOWN_MAGIC = {
    b"UnityFS": "UnityFS bundle",
    b"UnityRaw": "UnityRaw bundle",
    b"UnityWeb": "UnityWeb bundle",
    b"PK\x03\x04": "ZIP archive",
    b"MZ": "Windows PE executable/DLL",
    b"OggS": "Ogg audio",
    b"fLaC": "FLAC audio",
    b"RIFF": "RIFF container (WAV/AVI)",
    b"BKHD": "Wwise bank",
}


def json_safe(value, depth=0):
    if depth > 3:
        return repr(value)[:160]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, bytes):
        return {"kind": "bytes", "length": len(value), "prefix_hex": value[:24].hex()}
    if isinstance(value, (list, tuple)):
        return [json_safe(x, depth + 1) for x in value[:32]]
    if isinstance(value, dict):
        return {str(k): json_safe(v, depth + 1) for k, v in list(value.items())[:32]}
    for attr in ("path_id", "m_PathID", "file_id", "m_FileID"):
        try:
            v = getattr(value, attr)
            if isinstance(v, (int, str)):
                return {attr: v, "class": type(value).__name__}
        except Exception:
            pass
    return repr(value)[:240]


def object_name(obj, item=None):
    try:
        name = obj.peek_name()
        if name:
            return str(name)
    except Exception:
        pass
    for target in (item, obj):
        if target is None:
            continue
        for attr in ("m_Name", "name", "name_string"):
            try:
                name = getattr(target, attr, None)
                if name:
                    return str(name)
            except Exception:
                pass
    return ""


def file_magic(path):
    try:
        with path.open("rb") as f:
            head = f.read(32)
        for magic, label in KNOWN_MAGIC.items():
            if head.startswith(magic):
                return label
        if len(head) >= 4:
            if head[:4] == b"\x28\xb5\x2f\xfd":
                return "Zstandard stream"
            if head[:4] == b"\x04\x22\x4d\x18":
                return "LZ4 frame"
        return "unknown/binary"
    except OSError as exc:
        return "read-error: " + str(exc)


def sha256_file(path, chunk=4 * 1024 * 1024):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def all_files(root):
    for path in sorted(root.rglob("*")):
        if path.is_file():
            yield path


def bundle_candidates(root):
    for path in all_files(root):
        if path.suffix.lower() in BUNDLE_SUFFIXES or not path.suffix:
            yield path


def safe_attr(obj, name):
    try:
        return getattr(obj, name)
    except Exception:
        return None


def summarize_object(obj, bundle, deep=False):
    typ = getattr(getattr(obj, "type", None), "name", str(getattr(obj, "type", "unknown")))
    pid = safe_attr(obj, "path_id")
    record = {
        "bundle": bundle,
        "path_id": int(pid) if isinstance(pid, int) else str(pid),
        "type": typ,
        "byte_size": json_safe(safe_attr(obj, "byte_size") or safe_attr(obj, "size")),
        "name": "",
        "read_ok": False,
    }
    try:
        item = obj.read()
        record["read_ok"] = True
        record["name"] = object_name(obj, item)
        fields = {}
        field_names = {
            "Sprite": ("m_Rect", "m_Pivot", "m_Border", "m_AtlasTags", "m_PixelsToUnits",
                       "m_RD", "m_RenderDataKey", "m_AtlasTags"),
            "Texture2D": ("m_Width", "m_Height", "m_TextureFormat", "m_MipCount",
                          "m_CompleteImageSize", "m_StreamingMipmaps"),
            "AudioClip": ("m_Frequency", "m_Channels", "m_BitsPerSample", "m_Length",
                          "m_CompressionFormat", "m_LoadType"),
            "MonoBehaviour": ("m_Enabled", "m_Script", "m_GameObject"),
            "GameObject": ("m_Layer", "m_Tag", "m_IsActive", "m_Component"),
            "Transform": ("m_LocalPosition", "m_LocalRotation", "m_LocalScale", "m_Father", "m_Children"),
            "TextAsset": ("m_Script",),
            "Font": ("m_LineSpacing", "m_CharacterSpacing", "m_AsciiStartOffset"),
            "Material": ("m_Shader", "m_SavedProperties"),
            "Shader": ("m_ParsedForm", "m_CompilerPlatform"),
            "SpriteAtlas": ("m_PackedSprites", "m_PackedSpriteNamesToIndex", "m_RenderDataMap"),
            "AssetBundle": ("m_Container", "m_PreloadTable", "m_AssetBundleName"),
            "Animator": ("m_Controller", "m_Avatar"),
            "AnimationClip": ("m_SampleRate", "m_Legacy", "m_Compressed"),
            "Mesh": ("m_VertexCount", "m_IndexFormat", "m_SubMeshes"),
        }.get(typ, ("m_Script", "m_GameObject", "m_Container"))
        for key in field_names:
            value = safe_attr(item, key)
            if value is not None:
                if key == "m_Script" and isinstance(value, str):
                    fields[key] = {"length": len(value), "sample": value[:500]}
                else:
                    fields[key] = json_safe(value)
        if typ == "Texture2D":
            for key in ("m_Width", "m_Height", "m_TextureFormat", "m_MipCount"):
                value = safe_attr(item, key)
                if value is not None:
                    fields[key] = json_safe(value)
            try:
                image_data = safe_attr(item, "image_data")
                if image_data is not None:
                    fields["image_data_bytes"] = len(image_data)
            except Exception:
                pass
        if typ == "Sprite":
            # Do not force image decode here: this phase diagnoses serialized references
            # separately from texture decoding, which is tested in its own stage.
            rd = safe_attr(item, "m_RD")
            if rd is not None:
                for key in ("texture", "textureRect", "textureRectOffset", "settingsRaw", "uvTransform"):
                    value = safe_attr(rd, key)
                    if value is not None:
                        fields["render_data_" + key] = json_safe(value)
        if deep:
            record["fields"] = fields
        elif fields:
            record["fields"] = {k: fields[k] for k in list(fields)[:8]}
    except Exception as exc:
        record["read_error"] = str(exc)[:700]
        record["read_traceback"] = traceback.format_exc(limit=3)[-1200:]
    return record


def inspect_bundle(path, root, jsonl, deep=False):
    result = {
        "relative_path": str(path.relative_to(root)),
        "size_bytes": path.stat().st_size,
        "magic": file_magic(path),
        "loaded": False,
        "object_count": 0,
        "type_counts": {},
        "named_counts": {},
        "unity_versions": [],
        "serialized_files": [],
        "container_entries": 0,
        "errors": [],
    }
    try:
        env = UnityPy.load(str(path))
        result["loaded"] = True
        counts = collections.Counter()
        named = collections.Counter()
        versions = set()
        for sf_name, sf in getattr(env, "files", {}).items():
            metadata = safe_attr(sf, "metadata")
            ver = safe_attr(sf, "unity_version") or safe_attr(metadata, "unity_version")
            platform = safe_attr(sf, "target_platform")
            if platform is None:
                platform = safe_attr(metadata, "target_platform")
            if ver:
                versions.add(str(ver))
            result["serialized_files"].append({
                "name": str(sf_name),
                "unity_version": str(ver) if ver else None,
                "target_platform": json_safe(platform),
                "object_count": len(getattr(sf, "objects", {}) or {}),
                "type_tree_enabled": json_safe(safe_attr(metadata, "enable_type_tree")),
            })
        container = safe_attr(env, "container")
        if container is not None:
            try:
                result["container_entries"] = len(container)
            except Exception:
                pass
        for obj in env.objects:
            rec = summarize_object(obj, result["relative_path"], deep=deep)
            counts[rec["type"]] += 1
            if rec["name"]:
                named[rec["type"]] += 1
            jsonl.write(json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n")
        result["object_count"] = sum(counts.values())
        result["type_counts"] = dict(sorted(counts.items()))
        result["named_counts"] = dict(sorted(named.items()))
        result["unity_versions"] = sorted(versions)
    except Exception as exc:
        result["errors"].append({
            "stage": "load_or_iterate_bundle",
            "error": str(exc)[:1000],
            "traceback": traceback.format_exc(limit=5)[-1800:],
        })
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("game", help="Cuphead install folder or Cuphead_Data folder")
    ap.add_argument("-o", "--output", default="output/cuphead-diagnostic")
    ap.add_argument("--no-hash", action="store_true", help="skip SHA-256 of every file")
    ap.add_argument("--deep", action="store_true", help="include selected serialized fields for every object")
    ap.add_argument("--max-errors", type=int, default=1000)
    args = ap.parse_args(argv)

    start = time.time()
    supplied = pathlib.Path(args.game).expanduser().resolve()
    data = supplied / "Cuphead_Data" if (supplied / "Cuphead_Data").is_dir() else supplied
    if data.name.lower() != "cuphead_data" or not data.is_dir():
        ap.error("Expected a Cuphead installation folder or its Cuphead_Data directory")
    game_root = data.parent

    out = pathlib.Path(args.output).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    jsonl_path = out / "object-inventory.jsonl"
    csv_path = out / "file-inventory.csv"
    master_path = out / "CUPHEAD-MASTER-DIAGNOSTIC.json"

    files = list(all_files(game_root))
    ext_counts = collections.Counter()
    total_bytes = 0
    with csv_path.open("w", newline="", encoding="utf-8-sig") as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=[
            "relative_path", "size_bytes", "extension", "magic", "sha256"
        ])
        writer.writeheader()
        for i, path in enumerate(files, 1):
            size = path.stat().st_size
            total_bytes += size
            ext = path.suffix.lower() or "[no extension]"
            ext_counts[ext] += 1
            row = {
                "relative_path": str(path.relative_to(game_root)),
                "size_bytes": size,
                "extension": ext,
                "magic": file_magic(path),
                "sha256": "" if args.no_hash else sha256_file(path),
            }
            writer.writerow(row)
            if i % 100 == 0:
                print("[files] {}/{}".format(i, len(files)), flush=True)

    bundle_root = data / "StreamingAssets" / "AssetBundles"
    bundle_paths = list(bundle_candidates(data))
    assetbundle_files = sum(1 for p in bundle_paths if bundle_root in p.parents)
    bundle_reports = []
    global_types = collections.Counter()
    global_named = collections.Counter()
    errors = []
    with jsonl_path.open("w", encoding="utf-8") as jsonl:
        for i, path in enumerate(bundle_paths, 1):
            report = inspect_bundle(path, data, jsonl, deep=args.deep)
            bundle_reports.append(report)
            global_types.update(report["type_counts"])
            global_named.update(report["named_counts"])
            for err in report["errors"]:
                if len(errors) < args.max_errors:
                    errors.append(dict(bundle=report["relative_path"], **err))
            if i % 25 == 0:
                print("[UnityPy] {}/{} bundles; {} objects".format(
                    i, len(bundle_paths), sum(global_types.values())), flush=True)

    report = {
        "schema": 1,
        "game": "Cuphead",
        "diagnostic_tool": "cuphead_diagnostic.py",
        "started_unix": start,
        "elapsed_seconds": round(time.time() - start, 2),
        "installation": str(game_root),
        "cuphead_data": str(data),
        "unity_player": (data / "UnityPlayer.dll").is_file(),
        "globalgamemanagers": (data / "globalgamemanagers").is_file(),
        "managed_directory": (data / "Managed").is_dir(),
        "streaming_assets": (data / "StreamingAssets").is_dir(),
        "assetbundles_directory": str(bundle_root),
        "file_summary": {
            "files_total": len(files),
            "total_bytes": total_bytes,
            "extensions": dict(sorted(ext_counts.items())),
            "file_inventory_csv": str(csv_path),
            "sha256_enabled": not args.no_hash,
        },
        "unity_summary": {
            "serialized_files_found": len(bundle_paths),
            "assetbundle_files_found": assetbundle_files,
            "bundles_found": assetbundle_files,
            "bundles_loaded": sum(1 for x in bundle_reports if x["loaded"]),
            "bundles_failed": sum(1 for x in bundle_reports if not x["loaded"]),
            "object_count": sum(global_types.values()),
            "object_type_counts": dict(sorted(global_types.items())),
            "named_object_counts": dict(sorted(global_named.items())),
            "object_inventory_jsonl": str(jsonl_path),
            "deep_fields_enabled": args.deep,
        },
        "bundles": bundle_reports,
        "errors": errors,
        "diagnostic_complete": bool(files) and bool(bundle_paths) and all(x["loaded"] for x in bundle_reports),
        "next_step": "Use object-inventory.jsonl and bundle/type maps to design game-specific export and packing stages; do not assume TMNT schemas match Unity assets.",
        "diagnostic_archive": str(out / "CUPHEAD-DIAGNOSTIC-PACKAGE.zip"),
    }
    master_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    with zipfile.ZipFile(report["diagnostic_archive"], "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        archive.write(master_path, master_path.name)
        archive.write(jsonl_path, jsonl_path.name)
        archive.write(csv_path, csv_path.name)
    print(json.dumps({
        "files_total": len(files),
        "serialized_files_found": len(bundle_paths),
        "assetbundle_files_found": assetbundle_files,
        "bundles_loaded": report["unity_summary"]["bundles_loaded"],
        "objects": report["unity_summary"]["object_count"],
        "object_types": report["unity_summary"]["object_type_counts"],
        "diagnostic_complete": report["diagnostic_complete"],
        "report": str(master_path),
        "object_inventory": str(jsonl_path),
        "file_inventory": str(csv_path),
        "diagnostic_archive": report["diagnostic_archive"],
    }, indent=2, ensure_ascii=False))
    return 0 if bundle_paths and report["unity_summary"]["bundles_loaded"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
