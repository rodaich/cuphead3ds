#!/usr/bin/env python3
"""Inspect a local Cuphead (Steam/Windows) installation without modifying it."""
from __future__ import annotations
import argparse
import json
import os
import re
import sys
from pathlib import Path

APP_ID = "268910"
DATA_DIR = "Cuphead_Data"
VERSION_RE = re.compile(rb"Unity version:\s*([0-9]+\.[0-9]+\.[0-9]+[fp][0-9]+)")

def find_steam_install() -> Path | None:
    candidates: list[Path] = []
    roots = [
        Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")) / "Steam",
        Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Steam",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Steam",
    ]
    for root in roots:
        candidates.append(root / "steamapps" / "common" / "Cuphead")
        vdf = root / "steamapps" / "libraryfolders.vdf"
        if not vdf.exists():
            continue
        try:
            content = vdf.read_text(encoding="utf-8", errors="replace")
            for raw in re.findall(r'"path"\s*"([^"]+)"', content):
                library = Path(raw.replace("\\\\", "\\"))
                candidates.append(library / "steamapps" / "common" / "Cuphead")
        except OSError:
            pass
    for game in candidates:
        if (game / "Cuphead.exe").is_file() and (game / DATA_DIR).is_dir():
            return game
    return None

def read_unity_version(data_dir: Path) -> str | None:
    for name in ("globalgamemanagers", "resources.assets", "level0"):
        path = data_dir / name
        if not path.is_file():
            continue
        try:
            with path.open("rb") as stream:
                match = VERSION_RE.search(stream.read(4096))
            if match:
                return match.group(1).decode("ascii", errors="replace")
        except OSError:
            continue
    return None

def summarize_tree(root: Path) -> dict:
    counts: dict[str, int] = {}
    sizes: dict[str, int] = {}
    total_count = total_bytes = 0
    samples: list[str] = []
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d != ".git"]
        for name in files:
            path = Path(base) / name
            try:
                size = path.stat().st_size
            except OSError:
                continue
            ext = path.suffix.lower() or "<no extension>"
            counts[ext] = counts.get(ext, 0) + 1
            sizes[ext] = sizes.get(ext, 0) + size
            total_count += 1
            total_bytes += size
            if len(samples) < 24:
                samples.append(str(path.relative_to(root)))
    return {
        "file_count": total_count,
        "total_bytes": total_bytes,
        "extensions_by_count": dict(sorted(counts.items(), key=lambda x: x[1], reverse=True)[:20]),
        "largest_extension_groups_bytes": dict(sorted(sizes.items(), key=lambda x: x[1], reverse=True)[:15]),
        "sample_relative_paths": samples,
    }

def inspect(game_dir: Path) -> dict:
    game_dir = game_dir.expanduser().resolve()
    data_dir = game_dir / DATA_DIR
    required = {
        "Cuphead.exe": (game_dir / "Cuphead.exe").is_file(),
        "Cuphead_Data/": data_dir.is_dir(),
    }
    if not all(required.values()):
        raise ValueError("Pasta inválida: não encontrei Cuphead.exe e/ou Cuphead_Data.")
    managed = data_dir / "Managed"
    streaming = data_dir / "StreamingAssets"
    assetbundles = streaming / "AssetBundles"
    assets = sorted(data_dir.glob("*.assets"))
    resources = sorted(data_dir.glob("*.resource"))
    ress = sorted(data_dir.glob("*.resS"))
    levels = sorted(p.name for p in data_dir.glob("level*") if p.is_file())
    return {
        "tool": "Cuphead3DS installation probe",
        "probe_version": "0.1.0",
        "steam_app_id": APP_ID,
        "game_directory": str(game_dir),
        "unity_data_directory": str(data_dir),
        "unity_version_detected": read_unity_version(data_dir),
        "expected_components": required,
        "components": {
            "managed_directory": managed.is_dir(),
            "assembly_csharp": (managed / "Assembly-CSharp.dll").is_file(),
            "assembly_csharp_firstpass": (managed / "Assembly-CSharp-firstpass.dll").is_file(),
            "streaming_assets_directory": streaming.is_dir(),
            "asset_bundles_directory": assetbundles.is_dir(),
            "globalgamemanagers": (data_dir / "globalgamemanagers").is_file(),
            "resources_assets": (data_dir / "resources.assets").is_file(),
            "sharedassets_files": len(list(data_dir.glob("sharedassets*.assets"))),
            "level_files": len(levels),
        },
        "top_level_data_files": {
            "assets": [p.name for p in assets[:40]],
            "resource": [p.name for p in resources[:40]],
            "resS": [p.name for p in ress[:40]],
            "levels": levels[:80],
        },
        "managed_directory_summary": summarize_tree(managed) if managed.is_dir() else None,
        "streaming_assets_summary": summarize_tree(streaming) if streaming.is_dir() else None,
        "data_directory_summary": summarize_tree(data_dir),
        "notes": [
            "Metadata only: no game files were copied, extracted, modified or uploaded.",
            "Unity version detection is best-effort and may be null.",
            "This inventory is not evidence that a playable port exists.",
        ],
    }

def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect a local Cuphead Windows installation.")
    parser.add_argument("game_dir", nargs="?", help="Folder containing Cuphead.exe")
    parser.add_argument("-o", "--output", help="Write JSON report to this path")
    args = parser.parse_args()
    game_dir = Path(args.game_dir) if args.game_dir else find_steam_install()
    if game_dir is None:
        print("Cuphead não foi localizado automaticamente. Informe a pasta que contém Cuphead.exe.", file=sys.stderr)
        return 2
    try:
        report = inspect(game_dir)
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(rendered + "\n", encoding="utf-8")
        print(f"Relatório salvo em: {output.resolve()}")
    else:
        print(rendered)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
