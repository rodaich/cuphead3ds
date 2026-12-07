#!/usr/bin/env python3
"""Export a deliberately small set of Unity Sprite objects as local PNG files.

This is a local asset-processing tool. It does not upload or commit extracted game assets.
Install with: py -m pip install UnityPy
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path


def safe_name(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "_", value).strip("._")
    return value or "unnamed"


def candidate_files(inputs: list[Path]) -> list[Path]:
    found: list[Path] = []
    for item in inputs:
        if item.is_file():
            found.append(item)
        elif item.is_dir():
            for path in sorted(item.rglob("*")):
                if not path.is_file():
                    continue
                try:
                    with path.open("rb") as stream:
                        magic = stream.read(7)
                except OSError:
                    continue
                if magic in {b"UnityFS", b"UnityWeb", b"UnityRaw"}:
                    found.append(path)
    # Keep order while removing duplicate paths.
    return list(dict.fromkeys(path.resolve() for path in found))


def matches(name: str, exact: set[str], prefixes: tuple[str, ...]) -> bool:
    return name in exact or any(name.startswith(prefix) for prefix in prefixes)


def export_bundle(bundle_path: Path, output_dir: Path, exact: set[str],
                  prefixes: tuple[str, ...], max_per_prefix: int) -> tuple[list[dict], list[dict]]:
    import UnityPy

    env = UnityPy.load(str(bundle_path))
    exported: list[dict] = []
    errors: list[dict] = []
    prefix_counts = {prefix: 0 for prefix in prefixes}

    sprites = []
    for obj in env.objects:
        if obj.type.name != "Sprite":
            continue
        try:
            name = str(obj.peek_name() or "")
        except Exception:
            name = ""
        if not matches(name, exact, prefixes):
            continue
        sprites.append((name, obj))

    sprites.sort(key=lambda pair: (pair[0].casefold(), int(getattr(pair[1], "path_id", 0))))

    for name, obj in sprites:
        matching_prefix = next((p for p in prefixes if name.startswith(p)), None)
        if matching_prefix and max_per_prefix > 0:
            if prefix_counts[matching_prefix] >= max_per_prefix:
                continue

        path_id = getattr(obj, "path_id", None)
        try:
            sprite = obj.read()
            image = getattr(sprite, "image", None)
            if image is None:
                raise RuntimeError("UnityPy returned no Sprite.image")
            suffix = f"_{path_id}" if path_id is not None else ""
            filename = f"{safe_name(name)}{suffix}.png"
            destination = output_dir / filename
            destination.parent.mkdir(parents=True, exist_ok=True)
            image.save(destination, format="PNG")

            rect = getattr(sprite, "m_Rect", None)
            pivot = getattr(sprite, "m_Pivot", None)
            exported.append({
                "name": name,
                "path_id": path_id,
                "source_bundle": str(bundle_path),
                "image": filename,
                "width": int(image.width),
                "height": int(image.height),
                "mode": str(image.mode),
                "rect": str(rect) if rect is not None else None,
                "pivot": str(pivot) if pivot is not None else None,
            })
            if matching_prefix:
                prefix_counts[matching_prefix] += 1
        except Exception as exc:
            errors.append({
                "name": name,
                "path_id": path_id,
                "source_bundle": str(bundle_path),
                "error": str(exc)[:500],
            })

    return exported, errors


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Export selected Unity Sprite objects to local PNG files."
    )
    parser.add_argument("inputs", nargs="+", type=Path,
                        help="Unity bundle file(s) or directories containing UnityFS bundles")
    parser.add_argument("-o", "--output", type=Path, required=True,
                        help="output directory for PNGs and sprite-manifest.json")
    parser.add_argument("--name", action="append", default=[],
                        help="exact Sprite name to export (repeatable)")
    parser.add_argument("--prefix", action="append", default=[],
                        help="Sprite name prefix to export (repeatable)")
    parser.add_argument("--max-per-prefix", type=int, default=0,
                        help="maximum sprites per prefix; 0 exports all matching sprites")
    args = parser.parse_args()

    exact = set(args.name)
    prefixes = tuple(args.prefix)
    if not exact and not prefixes:
        parser.error("provide at least one --name or --prefix filter")
    if args.max_per_prefix < 0:
        parser.error("--max-per-prefix cannot be negative")

    files = candidate_files(args.inputs)
    if not files:
        print("No Unity bundle files found in the supplied inputs.", file=sys.stderr)
        return 2

    args.output.mkdir(parents=True, exist_ok=True)
    all_exported: list[dict] = []
    all_errors: list[dict] = []

    for index, bundle_path in enumerate(files, 1):
        try:
            exported, errors = export_bundle(
                bundle_path, args.output, exact, prefixes, args.max_per_prefix
            )
            all_exported.extend(exported)
            all_errors.extend(errors)
            print(f"[{index}/{len(files)}] {bundle_path.name}: "
                  f"{len(exported)} exported, {len(errors)} errors", file=sys.stderr)
        except Exception as exc:
            all_errors.append({
                "source_bundle": str(bundle_path),
                "error": str(exc)[:500],
            })

    manifest = {
        "tool": "Cuphead3DS selective Unity Sprite exporter",
        "version": "0.1.0",
        "source_files": [str(path) for path in files],
        "filters": {"exact_names": sorted(exact), "prefixes": list(prefixes)},
        "max_per_prefix": args.max_per_prefix,
        "exported_count": len(all_exported),
        "error_count": len(all_errors),
        "sprites": all_exported,
        "errors": all_errors,
        "notes": [
            "PNG files are written locally and are not copied to the source repository.",
            "This tool exports source sprites only; it does not perform 3DS texture conversion.",
            "Check image dimensions and alpha before creating Citro3D textures."
        ],
    }
    manifest_path = args.output / "sprite-manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"Exported {len(all_exported)} sprite(s); errors: {len(all_errors)}",
          file=sys.stderr)
    print(f"Manifest: {manifest_path}", file=sys.stderr)
    return 0 if all_exported and not all_errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
