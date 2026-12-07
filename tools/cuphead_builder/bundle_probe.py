#!/usr/bin/env python3
"""Inventory Cuphead Unity AssetBundles without extracting or modifying them."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

SIGNATURES = (
    (b"UnityFS", "UnityFS"),
    (b"UnityWeb", "UnityWeb"),
    (b"UnityRaw", "UnityRaw"),
    (b"UnityArchive", "UnityArchive"),
    (b"PK\x03\x04", "ZIP"),
    (b"\x1f\x8b", "GZIP"),
    (b"OggS", "OGG"),
    (b"RIFF", "RIFF"),
    (b"\x89PNG\r\n\x1a\n", "PNG"),
)


def classify(header: bytes) -> str:
    for magic, label in SIGNATURES:
        if header.startswith(magic):
            return label
    return "unknown"


def inspect(game_dir: Path) -> dict:
    game_dir = game_dir.expanduser().resolve()
    bundle_dir = game_dir / "Cuphead_Data" / "StreamingAssets" / "AssetBundles"
    if not (game_dir / "Cuphead.exe").is_file():
        raise ValueError(f"Cuphead.exe não encontrado em: {game_dir}")
    if not bundle_dir.is_dir():
        raise ValueError(f"AssetBundles não encontrado em: {bundle_dir}")

    records = []
    for path in sorted(p for p in bundle_dir.rglob("*") if p.is_file()):
        try:
            stat = path.stat()
            with path.open("rb") as stream:
                header = stream.read(64)
        except OSError as exc:
            records.append({
                "path": path.relative_to(bundle_dir).as_posix(),
                "error": str(exc),
            })
            continue
        records.append({
            "path": path.relative_to(bundle_dir).as_posix(),
            "size_bytes": stat.st_size,
            "signature": classify(header),
            "header_hex": header[:16].hex(),
        })

    totals: dict[str, dict[str, int]] = {}
    for item in records:
        if "signature" not in item:
            continue
        group = totals.setdefault(item["signature"], {"files": 0, "bytes": 0})
        group["files"] += 1
        group["bytes"] += item["size_bytes"]

    valid = [item for item in records if "size_bytes" in item]
    largest = sorted(valid, key=lambda item: item["size_bytes"], reverse=True)[:50]
    return {
        "tool": "Cuphead3DS AssetBundle probe",
        "probe_version": "0.1.0",
        "game_directory": str(game_dir),
        "assetbundle_directory": str(bundle_dir),
        "file_count": len(records),
        "total_bytes": sum(item.get("size_bytes", 0) for item in records),
        "signature_summary": totals,
        "largest_files": largest,
        "files": records,
        "notes": [
            "Metadata only: files are not extracted, copied, modified or uploaded.",
            "Signature detection reads only the first 64 bytes of each file.",
            "Unknown signatures require format-specific inspection before conversion.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Inventory local Cuphead Unity AssetBundles (metadata only)."
    )
    parser.add_argument("game_dir", help="Folder containing Cuphead.exe")
    parser.add_argument("-o", "--output", help="Write JSON report to this path")
    args = parser.parse_args()
    try:
        report = inspect(Path(args.game_dir))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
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
