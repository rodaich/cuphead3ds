#!/usr/bin/env python3
"""Read UnityFS bundle headers and report versions/flags (metadata only)."""
from __future__ import annotations

import argparse
import json
import struct
from collections import Counter
from pathlib import Path


def read_cstring(data: bytes, offset: int) -> tuple[str, int]:
    end = data.find(b"\0", offset)
    if end < 0:
        raise ValueError("unterminated UnityFS version string")
    return data[offset:end].decode("ascii", errors="replace"), end + 1


def parse_header(path: Path) -> dict:
    with path.open("rb") as stream:
        data = stream.read(4096)
    if not data.startswith(b"UnityFS\0"):
        return {"path": path.name, "error": "not UnityFS"}
    if len(data) < 16:
        return {"path": path.name, "error": "truncated header"}

    offset = 8
    format_version = struct.unpack_from(">I", data, offset)[0]
    offset += 4
    try:
        player_version, offset = read_cstring(data, offset)
        engine_version, offset = read_cstring(data, offset)
    except ValueError as exc:
        return {"path": path.name, "error": str(exc)}

    fixed_size = 8 + 4 + 4 + 4 + 4
    if len(data) < offset + fixed_size:
        return {"path": path.name, "error": "truncated fixed header"}

    total_size, compressed_info, uncompressed_info, flags = struct.unpack_from(
        ">QIII", data, offset
    )
    compression = flags & 0x3F
    compression_names = {
        0: "none",
        1: "LZMA",
        2: "LZ4",
        3: "LZ4HC",
    }
    actual_size = path.stat().st_size
    return {
        "path": path.name,
        "file_size": actual_size,
        "format_version": format_version,
        "player_version": player_version,
        "engine_version": engine_version,
        "declared_size": total_size,
        "declared_size_matches": total_size == actual_size,
        "compressed_blocks_info_size": compressed_info,
        "uncompressed_blocks_info_size": uncompressed_info,
        "flags_hex": f"0x{flags:08x}",
        "block_info_at_end": bool(flags & 0x80),
        "blocks_info_compression_code": compression,
        "blocks_info_compression": compression_names.get(compression, "unknown"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Inspect UnityFS headers in a local AssetBundles folder."
    )
    parser.add_argument("assetbundle_dir", help="Folder containing UnityFS bundles")
    parser.add_argument("-o", "--output", help="JSON output path")
    args = parser.parse_args()
    root = Path(args.assetbundle_dir).expanduser().resolve()
    if not root.is_dir():
        parser.error(f"Diretório não encontrado: {root}")

    files = sorted(p for p in root.rglob("*") if p.is_file())
    results = [parse_header(p) for p in files]
    versions = Counter(
        (r.get("format_version"), r.get("player_version"), r.get("engine_version"))
        for r in results if "error" not in r
    )
    compression = Counter(
        r.get("blocks_info_compression", "error")
        for r in results
    )
    report = {
        "tool": "Cuphead3DS UnityFS header probe",
        "probe_version": "0.1.0",
        "directory": str(root),
        "files_scanned": len(files),
        "valid_unityfs": sum("error" not in r for r in results),
        "version_summary": [
            {"format_version": k[0], "player_version": k[1],
             "engine_version": k[2], "files": v}
            for k, v in versions.items()
        ],
        "blocks_info_compression_summary": dict(compression),
        "bundles": results,
        "notes": [
            "Metadata only: no decompression, extraction, copying or modification.",
            "Compression field describes the UnityFS blocks-info section only.",
            "It does not establish the compression used by each data block.",
        ],
    }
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
