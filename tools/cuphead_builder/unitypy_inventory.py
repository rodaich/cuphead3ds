#!/usr/bin/env python3
"""Inventory Unity objects in Cuphead UnityFS bundles with UnityPy.

Metadata only: this tool does not export textures, audio, meshes or game files.
Install with: py -m pip install UnityPy
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

TARGET_TYPES = {
    "Texture2D", "Sprite", "SpriteAtlas", "AnimationClip",
    "AnimatorController", "Mesh", "AudioClip", "TextAsset",
    "MonoBehaviour", "GameObject", "Transform", "SpriteRenderer",
}


def safe_name(obj) -> str:
    try:
        return str(obj.peek_name() or "")
    except Exception:
        try:
            value = obj.parse_as_object()
            return str(getattr(value, "m_Name", getattr(value, "name", "")) or "")
        except Exception:
            return ""


def inspect_bundle(path: Path) -> dict:
    import UnityPy

    env = UnityPy.load(str(path))
    counts = Counter()
    objects = []
    container_paths = {}
    try:
        for asset_path, obj in env.container.items():
            container_paths[(getattr(obj, "path_id", None), getattr(obj, "path_id", None))] = str(asset_path)
    except Exception:
        pass

    for obj in env.objects:
        type_name = obj.type.name
        counts[type_name] += 1
        if type_name not in TARGET_TYPES:
            continue

        item = {
            "type": type_name,
            "name": safe_name(obj),
            "path_id": getattr(obj, "path_id", None),
        }
        try:
            data = obj.parse_as_object()
            if type_name == "Texture2D":
                item.update({
                    "width": getattr(data, "m_Width", None),
                    "height": getattr(data, "m_Height", None),
                    "texture_format": str(getattr(data, "m_TextureFormat", "")),
                })
            elif type_name == "Sprite":
                item.update({
                    "rect": str(getattr(data, "m_Rect", "")),
                    "pivot": str(getattr(data, "m_Pivot", "")),
                })
            elif type_name == "AudioClip":
                item["frequency"] = getattr(data, "m_Frequency", None)
                item["channels"] = getattr(data, "m_Channels", None)
                item["bits_per_sample"] = getattr(data, "m_BitsPerSample", None)
            elif type_name == "AnimationClip":
                binding_constant = getattr(data, "m_ClipBindingConstant", None)
                if isinstance(binding_constant, dict):
                    bindings = binding_constant.get("genericBindings", [])
                else:
                    bindings = getattr(binding_constant, "genericBindings", []) or []
                item["binding_count"] = len(bindings)
        except Exception as exc:
            item["metadata_error"] = str(exc)[:240]
        objects.append(item)

    container = []
    try:
        for asset_path, obj in env.container.items():
            container.append({
                "path": str(asset_path),
                "type": obj.type.name,
                "name": safe_name(obj),
                "path_id": getattr(obj, "path_id", None),
            })
    except Exception:
        pass

    versions = set()
    for asset in getattr(env, "files", {}).values():
        version = getattr(asset, "unity_version", None)
        if version:
            versions.add(str(version))

    return {
        "bundle": str(path),
        "size_bytes": path.stat().st_size,
        "unity_versions": sorted(versions),
        "object_count": sum(counts.values()),
        "type_counts": dict(sorted(counts.items())),
        "objects": objects,
        "container": container,
    }


def is_unity_candidate(path: Path) -> bool:
    name = path.name.lower()
    if name in {"globalgamemanagers", "resources.assets"}:
        return True
    if re.fullmatch(r"(?:sharedassets\d+|level\d+)\.assets", name):
        return True
    try:
        with path.open("rb") as stream:
            return stream.read(7) in {b"UnityFS", b"UnityWeb", b"UnityRaw"}
    except OSError:
        return False


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Inventory Unity serialized objects in Cuphead bundles; no asset extraction."
    )
    parser.add_argument("input", type=Path, help="UnityFS bundle file or directory")
    parser.add_argument("-o", "--output", type=Path, help="write JSON report")
    parser.add_argument("--limit", type=int, default=0,
                        help="inspect at most N bundles (0 means all)")
    args = parser.parse_args()

    paths = [args.input] if args.input.is_file() else sorted(
        p for p in args.input.rglob("*") if p.is_file() and is_unity_candidate(p)
    )
    if args.limit > 0:
        paths = paths[:args.limit]

    bundles, errors = [], []
    for index, path in enumerate(paths, 1):
        try:
            bundles.append(inspect_bundle(path))
        except Exception as exc:
            errors.append({"bundle": str(path), "error": str(exc)[:500]})
        if index % 25 == 0:
            print(f"Inspected {index}/{len(paths)}", file=sys.stderr)

    all_counts = Counter()
    for bundle in bundles:
        all_counts.update(bundle["type_counts"])

    report = {
        "tool": "Cuphead3DS UnityPy object inventory",
        "version": "0.1.0",
        "files_scanned": len(paths),
        "parsed": len(bundles),
        "errors": len(errors),
        "object_type_totals": dict(sorted(all_counts.items())),
        "bundles": bundles,
        "errors_detail": errors,
        "notes": [
            "Metadata only: no proprietary assets are exported or copied.",
            "Object parse errors are recorded per object and do not stop the bundle scan.",
            "UnityPy performs UnityFS decompression and serialized-object parsing.",
            "This inventory is not proof that a scene or gameplay system is ready for 3DS."
        ],
    }
    encoded = json.dumps(report, indent=2, ensure_ascii=False)
    if args.output:
        args.output.write_text(encoded + "\n", encoding="utf-8")
    else:
        print(encoded)
    print(f"Parsed {len(bundles)}/{len(paths)} bundle(s); errors: {len(errors)}", file=sys.stderr)
    return 0 if bundles and not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
