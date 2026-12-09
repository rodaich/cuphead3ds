#!/usr/bin/env python3
"""Index the original ordered Unity scenes from a local Cuphead installation.

This metadata-only command neither copies game assets nor loads a playable
scene. Unity BuildSettings controls the order; level file names alone do not.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path


SETTINGS_CONTAINERS = frozenset({"globalgamemanagers", "globalgamemanagers.assets", "maindata"})
SCENE_KEYS = ("scenes", "m_Scenes", "levels")
SCENE_PATH_KEYS = ("path", "m_Path")


class StageIndexError(ValueError):
    """The installation does not uniquely prove the requested scene mapping."""


def children_by_name(parent: Path) -> dict[str, list[Path]]:
    wanted = {}
    for path in parent.iterdir():
        wanted.setdefault(path.name.casefold(), []).append(path)
    return wanted


def data_directory(directory: Path) -> Path:
    source = directory.resolve(strict=True)
    if not source.is_dir():
        raise StageIndexError("installation path must be a directory")
    names = children_by_name(source)
    nested = names.get("cuphead_data", [])
    direct = bool(SETTINGS_CONTAINERS & names.keys())
    if len(nested) > 1 or (nested and direct):
        raise StageIndexError("ambiguous Cuphead_Data directory")
    if nested:
        if not nested[0].is_dir() or nested[0].is_symlink():
            raise StageIndexError("Cuphead_Data must be a real directory")
        return nested[0]
    if direct:
        return source
    raise StageIndexError("expected the Cuphead installation folder or Cuphead_Data")


def scene_path(value: object) -> str:
    if not isinstance(value, str) or not value:
        raise StageIndexError("BuildSettings scene path must be a nonempty string")
    if any(ord(c) < 32 or ord(c) == 127 or c in ':*?"<>|' for c in value):
        raise StageIndexError("BuildSettings contains an unsafe scene path")
    normalized = value.replace("\\", "/")
    if any(part in ("", ".", "..") or part.rstrip(" .") != part
           for part in normalized.split("/")):
        raise StageIndexError("BuildSettings contains a non-relative or unsafe scene path")
    if not normalized.casefold().endswith(".unity"):
        raise StageIndexError("BuildSettings scene path must end in .unity")
    return normalized


def scene_entries(tree: dict) -> list[str]:
    if not isinstance(tree, dict):
        raise StageIndexError("BuildSettings typetree did not decode to an object")
    arrays = [key for key in SCENE_KEYS if key in tree]
    if len(arrays) != 1:
        raise StageIndexError("BuildSettings must contain one recognized ordered scene array")
    settings = tree[arrays[0]]
    if not isinstance(settings, list) or not settings:
        raise StageIndexError("BuildSettings ordered scene array is empty or unsupported")
    ordered, seen = [], set()
    for value in settings:
        if isinstance(value, dict):
            if "enabled" in value or "m_Enabled" in value:
                # Editor settings can contain disabled entries; never turn an
                # EditorBuildSettings array into player build-index evidence.
                raise StageIndexError("editor-style scene enable flags are not a player BuildSettings list")
            keys = [key for key in SCENE_PATH_KEYS if key in value]
            if len(keys) != 1:
                raise StageIndexError("BuildSettings scene object must contain one unambiguous path")
            value = value[keys[0]]
        path = scene_path(value)
        if path.casefold() in seen:
            raise StageIndexError("duplicate scene path in BuildSettings")
        seen.add(path.casefold())
        ordered.append(path)
    return ordered


def build_settings(data: Path, names: dict, loader) -> tuple[str, dict]:
    result = []
    for filename in sorted(SETTINGS_CONTAINERS):
        options = names.get(filename, [])
        if len(options) > 1:
            raise StageIndexError(f"ambiguous case variants of {filename}")
        if not options:
            continue
        path = options[0]
        if path.is_symlink() or not path.is_file():
            raise StageIndexError(f"{filename} must be a regular file, not a link")
        try:
            environment = loader(str(path))
            for obj in environment.objects:
                if getattr(obj.type, "name", None) != "BuildSettings":
                    continue
                parser = getattr(obj, "parse_as_dict", None)
                if parser is None:
                    parser = obj.read_typetree
                result.append((path.name, parser()))
        except Exception as exc:
            raise StageIndexError(f"cannot read Unity BuildSettings from {filename}: {type(exc).__name__}") from exc
    if len(result) != 1:
        raise StageIndexError(f"expected exactly one player BuildSettings object; found {len(result)}")
    return result[0]


def matching_level(names: dict, index: int) -> str | None:
    label = f"level{index}"
    matches = names.get(label, [])
    if len(matches) > 1:
        raise StageIndexError(f"ambiguous case variants of {label}")
    if not matches:
        return None
    item = matches[0]
    if item.is_symlink() or not item.is_file():
        raise StageIndexError(f"{label} must be a regular file, not a link")
    return item.name


def create_index(install: Path, *, loader=None) -> dict:
    data = data_directory(install)
    names = children_by_name(data)
    if loader is None:
        try:
            import UnityPy
        except ImportError as exc:
            raise StageIndexError("UnityPy missing; install it with python -m pip install UnityPy") from exc
        loader = UnityPy.load
    origin, tree = build_settings(data, names, loader)
    scenes = [
        {"build_index": idx, "scene_path": path, "serialized_level": matching_level(names, idx)}
        for idx, path in enumerate(scene_entries(tree))
    ]
    return {"schema": 1, "build_settings_file": origin, "scenes": scenes}


def select_scene(index: dict, selector: str, *, require_level=False) -> dict:
    if re.fullmatch(r"(0|[1-9][0-9]{0,8})", selector):
        match = [scene for scene in index["scenes"] if scene["build_index"] == int(selector)]
    else:
        exact = scene_path(selector).casefold()
        match = [scene for scene in index["scenes"] if scene["scene_path"].casefold() == exact]
    if len(match) != 1:
        raise StageIndexError("no unique match: specify an exact Unity scene path or its build index")
    if require_level and match[0]["serialized_level"] is None:
        raise StageIndexError("the selected scene's levelN file is not present in Cuphead_Data")
    return match[0]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installation", type=Path, help="Cuphead install folder, or Cuphead_Data itself")
    parser.add_argument("--scene", help="select one exact scene path or nonnegative build index")
    parser.add_argument("--require-level", action="store_true", help="fail if the selected levelN file is missing")
    args = parser.parse_args(argv)
    if args.require_level and args.scene is None:
        parser.error("--require-level needs --scene")
    try:
        payload = create_index(args.installation)
        if args.scene is not None:
            payload = {"schema": payload["schema"], "build_settings_file": payload["build_settings_file"],
                       "scene": select_scene(payload, args.scene, require_level=args.require_level)}
    except (StageIndexError, OSError) as exc:
        print(f"stage index: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
