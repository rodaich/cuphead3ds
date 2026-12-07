#!/usr/bin/env python3
"""Cuphead3DS first-pass asset pipeline.

Reads Cuphead UnityFS bundles with UnityPy and exports a small, deterministic
player-sprite set for the first native 3DS renderer test. Game assets stay local:
this tool never copies them into the repository.

Install:
    py -m pip install UnityPy Pillow

Example:
    py tools/cuphead_builder/cuphead_asset_pipeline.py ^
      "D:\Games\Cuphead\Cuphead_Data\StreamingAssets\AssetBundles\atlas_player" ^
      -o build\cuphead_player_probe

The output is source PNGs plus a JSON manifest. It is NOT yet a 3DS texture
container and does not claim to build a playable game.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from unitypy_export_sprites import candidate_files, export_bundle

DEFAULT_PREFIXES = (
    "cuphead_idle_",
    "cuphead_run_",
    "cuphead_jump_",
    "cuphead_shoot_straight_",
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Extract a first Cuphead player sprite set from UnityFS bundles."
    )
    parser.add_argument(
        "inputs", nargs="+", type=Path,
        help="UnityFS bundle file(s), or directories containing bundles",
    )
    parser.add_argument(
        "-o", "--output", type=Path, required=True,
        help="local output directory; extracted game assets are not committed",
    )
    parser.add_argument(
        "--prefix", action="append", default=None,
        help="sprite prefix to export (repeatable); defaults to Cuphead idle/run/jump/shoot",
    )
    parser.add_argument(
        "--max-per-prefix", type=int, default=0,
        help="maximum frames per prefix; 0 exports every matching frame",
    )
    parser.add_argument(
        "--allow-partial", action="store_true",
        help="return success when at least one sprite was exported despite individual errors",
    )
    args = parser.parse_args()

    if args.max_per_prefix < 0:
        parser.error("--max-per-prefix cannot be negative")

    prefixes = tuple(args.prefix) if args.prefix else DEFAULT_PREFIXES
    files = candidate_files(args.inputs)
    if not files:
        print("Nenhum bundle UnityFS encontrado nos caminhos informados.", file=sys.stderr)
        return 2

    args.output.mkdir(parents=True, exist_ok=True)
    exported: list[dict] = []
    errors: list[dict] = []

    for index, bundle_path in enumerate(files, 1):
        try:
            found, failed = export_bundle(
                bundle_path, args.output, set(), prefixes, args.max_per_prefix
            )
            exported.extend(found)
            errors.extend(failed)
            print(
                f"[{index}/{len(files)}] {bundle_path.name}: "
                f"{len(found)} sprites exportados, {len(failed)} falhas",
                file=sys.stderr,
            )
        except Exception as exc:
            errors.append({
                "source_bundle": str(bundle_path),
                "error": f"{type(exc).__name__}: {str(exc)[:500]}",
            })

    dimensions = Counter(f'{item["width"]}x{item["height"]}' for item in exported)
    report = {
        "tool": "Cuphead3DS UnityPy player asset pipeline",
        "version": "0.1.0",
        "source_files": [str(path) for path in files],
        "filters": {"prefixes": list(prefixes)},
        "max_per_prefix": args.max_per_prefix,
        "exported_count": len(exported),
        "error_count": len(errors),
        "dimension_summary": dict(sorted(dimensions.items())),
        "sprites": exported,
        "errors": errors,
        "next_stage": "Convert validated PNGs to a Citro3D/PICA200 texture resource and render them in a 3DSX smoke test.",
        "limitations": [
            "Uses UnityPy for UnityFS and serialized Unity Sprite data; TMNTExtract cannot read Cuphead bundles.",
            "Exports local PNGs only; it does not create .t3x, .3dsx, or .cia files.",
            "AnimationClip, MonoBehaviour, scene logic, and audio conversion are not implemented by this first-pass pipeline.",
            "No extracted proprietary game assets are written to the Git repository.",
        ],
    }
    report_path = args.output / "cuphead-player-assets.json"
    report_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    print(
        f"Concluído: {len(exported)} sprites; {len(errors)} falhas. "
        f"Relatório: {report_path}",
        file=sys.stderr,
    )
    if not exported:
        return 1
    if errors and not args.allow_partial:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
