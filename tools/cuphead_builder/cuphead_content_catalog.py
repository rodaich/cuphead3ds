#!/usr/bin/env python3
"""Build a diagnostic-driven content catalog for Cuphead's Unity AssetBundles.

This is the first data stage for a native runtime: it indexes menu/UI, scenes,
player, enemies, bosses, animation, audio and environment objects without
pretending that Unity assets alone contain the original game's executable logic.
"""
from __future__ import annotations

import argparse
import csv
import json
import pathlib
import re
import sys
import time
from collections import Counter, defaultdict

try:
    import UnityPy
except ImportError:
    UnityPy = None

TYPE_NAMES = {
    "Sprite", "Texture2D", "SpriteAtlas", "GameObject", "Transform",
    "RectTransform", "MonoBehaviour", "MonoScript", "AnimationClip",
    "Animator", "AnimatorController", "AnimatorOverrideController",
    "AudioClip", "TextAsset", "Font", "Material", "Mesh", "PrefabInstance",
    "SceneAsset", "VideoClip", "Shader"
}
CATEGORY_RULES = [
    ("boss", re.compile(r"boss|devil|king.?dice|root.?pack|goopy|hilda|cagney|ribby|croaks|baroness|beppi|werner|dr.?kahl|sally|rumor|cala.?maria|phantom|grim|briney|moonshine|glumstone|mortimer|howling|esther|chef.?salt", re.I)),
    ("enemy", re.compile(r"enemy|minion|pawn|knight|bishop|rook|queen|slime|fly|bee|ghost|carrot|potato|onion|lobber|juggler|bumper|bouncer", re.I)),
    ("player", re.compile(r"cuphead|mugman|ms.?chalice|player|parry|dash|shoot|super|chaser|spread|lobber|charge", re.I)),
    ("menu_ui", re.compile(r"menu|title|frontend|select|map|island|pause|option|setting|button|cursor|save.?slot|loading|result|win|lose|death|retry|ready", re.I)),
    ("level_environment", re.compile(r"level|stage|background|foreground|platform|ground|terrain|cloud|tree|castle|bakery|forest|carnival|casino|graveyard|dock|ship|mountain|cave|factory|theatre|pyramid", re.I)),
    ("audio", re.compile(r"music|bgm|sound|sfx|voice|audio|ambience|ambient", re.I)),
    ("animation_vfx", re.compile(r"anim|fx|vfx|effect|particle|smoke|fire|explosion|spark|flash", re.I)),
]

def safe_name(obj, data):
    for value in (getattr(obj, "peek_name", lambda: None)(), getattr(data, "m_Name", None),
                  getattr(data, "name", None)):
        if value:
            return str(value)
    return ""

def pptr_id(value):
    if value is None:
        return 0
    for key in ("path_id", "m_PathID"):
        got = getattr(value, key, None)
        if got is not None:
            try:
                return int(got)
            except (TypeError, ValueError):
                pass
    return 0

def classify(bundle, name, typ):
    haystack = bundle + " " + name
    if typ == "AudioClip":
        return "audio"
    if typ in ("AnimationClip", "Animator", "AnimatorController", "AnimatorOverrideController"):
        return "animation_vfx"
    for category, pattern in CATEGORY_RULES:
        if pattern.search(haystack):
            return category
    if typ in ("Font", "TextAsset"):
        return "menu_ui"
    if typ in ("Sprite", "Texture2D", "SpriteAtlas", "Material", "Mesh", "Shader"):
        return "uncategorized_visual"
    if typ in ("GameObject", "Transform", "RectTransform", "MonoBehaviour", "PrefabInstance", "SceneAsset"):
        return "uncategorized_gameobject"
    return "other"

def selected_fields(data, typ):
    result = {}
    keys = {
        "Sprite": ("m_Rect", "m_Pivot", "m_Border", "m_PixelsToUnits"),
        "Texture2D": ("m_Width", "m_Height", "m_TextureFormat", "m_MipCount"),
        "AudioClip": ("m_Channels", "m_Frequency", "m_Length", "m_LoadType", "m_CompressionFormat"),
        "AnimationClip": ("m_SampleRate", "m_Legacy", "m_AnimationType"),
        "MonoBehaviour": ("m_Enabled",),
        "GameObject": ("m_Layer", "m_IsActive"),
        "MonoScript": ("m_ClassName", "m_Namespace", "m_AssemblyName", "m_ExecutionOrder", "m_IsEditorScript"),
    }.get(typ, ())
    for key in keys:
        value = getattr(data, key, None)
        if value is not None:
            try:
                if hasattr(value, "__dict__"):
                    value = {k: str(v) for k, v in vars(value).items() if not k.startswith("_")}
                elif isinstance(value, (str, int, float, bool, list, tuple)):
                    value = value if len(str(value)) < 500 else str(value)[:500]
                else:
                    value = str(value)[:500]
                result[key] = value
            except Exception:
                pass
    if typ == "MonoBehaviour":
        script = getattr(data, "m_Script", None)
        result["script_path_id"] = pptr_id(script)
    if typ == "GameObject":
        components = []
        for component in getattr(data, "m_Component", []) or []:
            ptr = getattr(component, "component", component)
            pid = pptr_id(ptr)
            if pid:
                components.append(pid)
        result["component_path_ids"] = components
    if typ in ("Transform", "RectTransform"):
        result["game_object_path_id"] = pptr_id(getattr(data, "m_GameObject", None))
        result["father_path_id"] = pptr_id(getattr(data, "m_Father", None))
        result["child_path_ids"] = [pptr_id(x) for x in (getattr(data, "m_Children", []) or [])]
    return result

def discover_bundles(root):
    base = root / "StreamingAssets" / "AssetBundles"
    if not base.is_dir():
        raise FileNotFoundError("AssetBundles directory not found: " + str(base))
    return sorted(p for p in base.rglob("*") if p.is_file())

def _group_by_bundle(records):
    grouped = defaultdict(list)
    for record in records:
        grouped[record["bundle"]].append(record)
    return grouped

def build_catalog(game, output):
    if UnityPy is None:
        raise RuntimeError("UnityPy missing. Install with: py -m pip install UnityPy Pillow")
    data = game / "Cuphead_Data" if (game / "Cuphead_Data").is_dir() else game
    if data.name.lower() != "cuphead_data":
        raise ValueError("Select the Cuphead install directory or Cuphead_Data.")
    bundles = discover_bundles(data.parent)
    output.mkdir(parents=True, exist_ok=True)
    records = []
    type_counts = Counter()
    category_counts = Counter()
    bundle_counts = Counter()
    errors = []
    for index, bundle_path in enumerate(bundles, 1):
        bundle_name = bundle_path.name
        try:
            env = UnityPy.load(str(bundle_path))
        except Exception as exc:
            errors.append({"bundle": bundle_name, "error": str(exc)[:500]})
            continue
        for obj in env.objects:
            typ = getattr(getattr(obj, "type", None), "name", "Unknown")
            if typ not in TYPE_NAMES:
                continue
            try:
                parsed = obj.read()
                name = safe_name(obj, parsed)
                category = classify(bundle_name, name, typ)
                record = {
                    "bundle": bundle_name,
                    "path": str(bundle_path.relative_to(data.parent)),
                    "path_id": int(getattr(obj, "path_id", 0)),
                    "type": typ,
                    "name": name,
                    "category": category,
                    "fields": selected_fields(parsed, typ),
                }
                records.append(record)
                type_counts[typ] += 1
                category_counts[category] += 1
                bundle_counts[bundle_name] += 1
            except Exception as exc:
                errors.append({"bundle": bundle_name, "path_id": int(getattr(obj, "path_id", 0)),
                               "type": typ, "error": str(exc)[:300]})
        if index % 25 == 0:
            print("[catalog] {}/{} bundles".format(index, len(bundles)), flush=True)

    # Resolve MonoBehaviour script pointers to their MonoScript class names.
    for bundle, objects in _group_by_bundle(records).items():
        scripts = {rec["path_id"]: rec for rec in objects if rec["type"] == "MonoScript"}
        for rec in objects:
            if rec["type"] == "MonoBehaviour":
                script_id = rec["fields"].get("script_path_id", 0)
                script = scripts.get(script_id)
                if script:
                    sf = script["fields"]
                    rec["fields"]["script_class"] = sf.get("m_ClassName", "")
                    rec["fields"]["script_namespace"] = sf.get("m_Namespace", "")
                    rec["fields"]["script_assembly"] = sf.get("m_AssemblyName", "")

    # Resolve GameObject and Transform links inside each bundle without assuming Unity instance IDs are global.
    by_bundle = defaultdict(dict)
    for rec in records:
        by_bundle[rec["bundle"]][rec["path_id"]] = rec
    hierarchy = []
    for bundle, objects in by_bundle.items():
        for rec in objects.values():
            if rec["type"] not in ("Transform", "RectTransform"):
                continue
            fields = rec["fields"]
            go = objects.get(fields.get("game_object_path_id"))
            if go:
                hierarchy.append({
                    "bundle": bundle,
                    "game_object": go["name"],
                    "game_object_path_id": go["path_id"],
                    "transform_path_id": rec["path_id"],
                    "parent_transform_path_id": fields.get("father_path_id", 0),
                    "child_transform_path_ids": fields.get("child_path_ids", []),
                    "category": go["category"],
                })

    catalog = {
        "schema": 1,
        "source": str(data.parent),
        "unity_data": str(data),
        "bundles_scanned": len(bundles),
        "objects_indexed": len(records),
        "type_counts": dict(sorted(type_counts.items())),
        "category_counts": dict(sorted(category_counts.items())),
        "bundle_object_counts": dict(sorted(bundle_counts.items())),
        "objects": records,
        "hierarchy_links": hierarchy,
        "errors": errors,
        "runtime_status": {
            "asset_catalog": "generated",
            "native_menu": "not_implemented",
            "native_level_runtime": "not_implemented",
            "native_enemy_ai": "not_implemented",
            "native_boss_ai": "not_implemented",
            "note": "This catalog indexes content. It does not convert Unity MonoBehaviour gameplay logic into native 3DS code."
        }
    }
    json_path = output / "cuphead-gameplay-catalog.json"
    json_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    csv_path = output / "cuphead-gameplay-catalog.csv"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=("bundle", "path", "path_id", "type", "name", "category"))
        writer.writeheader()
        for rec in records:
            writer.writerow({k: rec[k] for k in writer.fieldnames})
    summary = {
        "schema": 1, "bundles_scanned": len(bundles), "objects_indexed": len(records),
        "type_counts": dict(type_counts), "category_counts": dict(category_counts),
        "hierarchy_links": len(hierarchy), "errors": len(errors),
        "json": str(json_path), "csv": str(csv_path)
    }
    (output / "cuphead-gameplay-catalog-summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", help="Cuphead install folder or Cuphead_Data")
    parser.add_argument("--output", default="build/cuphead-content-catalog")
    args = parser.parse_args(argv)
    try:
        result = build_catalog(pathlib.Path(args.game).expanduser().resolve(),
                               pathlib.Path(args.output).expanduser().resolve())
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        print("Cuphead catalog failed: {}: {}".format(type(exc).__name__, exc), file=sys.stderr)
        return 1

if __name__ == "__main__":
    sys.exit(main())
