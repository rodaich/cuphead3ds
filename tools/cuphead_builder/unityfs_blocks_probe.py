#!/usr/bin/env python3
"""Cuphead3DS UnityFS v6 metadata reader.

Reads UnityFS headers and the Blocks Info table using UnityFS big-endian integer encoding. It does not extract assets,
write bundle contents, or decompress the bundle's data blocks.
Requires: pip install lz4
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

MAX_BLOCKS_INFO = 64 * 1024 * 1024
MAX_RECORDS = 1_000_000
COMPRESSION = {0: "none", 1: "LZMA", 2: "LZ4", 3: "LZ4HC"}


class UnityFSError(ValueError):
    pass


class Reader:
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0

    def take(self, size: int) -> bytes:
        if size < 0 or self.pos + size > len(self.data):
            raise UnityFSError("unexpected end of data")
        out = self.data[self.pos:self.pos + size]
        self.pos += size
        return out

    def unpack(self, fmt: str):
        size = struct.calcsize(fmt)
        return struct.unpack(fmt, self.take(size))

    def u8(self) -> int:
        return self.unpack(">B")[0]

    def u16(self) -> int:
        return self.unpack(">H")[0]

    def u32(self) -> int:
        return self.unpack(">I")[0]

    def u64(self) -> int:
        return self.unpack(">Q")[0]

    def cstring(self) -> str:
        end = self.data.find(b"\0", self.pos)
        if end < 0:
            raise UnityFSError("unterminated node path")
        raw = self.data[self.pos:end]
        self.pos = end + 1
        return raw.decode("utf-8", errors="replace")


def read_unityfs_header(data: bytes) -> dict:
    r = Reader(data)
    signature = r.take(7)
    if signature != b"UnityFS":
        raise UnityFSError("not a UnityFS bundle")
    if r.u8() != 0:
        raise UnityFSError("invalid UnityFS signature terminator")
    version = r.u32()
    player = r.cstring()
    engine = r.cstring()
    declared_size = r.u64()
    compressed_info_size = r.u32()
    uncompressed_info_size = r.u32()
    flags = r.u32()

    if compressed_info_size > MAX_BLOCKS_INFO or uncompressed_info_size > MAX_BLOCKS_INFO:
        raise UnityFSError("Blocks Info size exceeds safety limit")
    if declared_size != len(data):
        size_matches = False
    else:
        size_matches = True

    info_at_end = bool(flags & 0x80)
    info_offset = len(data) - compressed_info_size if info_at_end else r.pos
    info_end = info_offset + compressed_info_size
    if info_offset < r.pos or info_end > len(data):
        raise UnityFSError("Blocks Info range is outside bundle")

    return {
        "format_version": version,
        "player_version": player,
        "engine_version": engine,
        "declared_size": declared_size,
        "actual_size": len(data),
        "declared_size_matches": size_matches,
        "compressed_blocks_info_size": compressed_info_size,
        "uncompressed_blocks_info_size": uncompressed_info_size,
        "flags_hex": f"0x{flags:08X}",
        "block_info_at_end": info_at_end,
        "blocks_info_compression_code": flags & 0x3F,
        "blocks_info_compression": COMPRESSION.get(flags & 0x3F, "unknown"),
        "blocks_info_offset": info_offset,
        "header_size": r.pos,
    }


def decode_blocks_info(raw: bytes, expected_size: int, compression: int) -> bytes:
    # UnityFS Blocks Info starts with a 16-byte hash, followed by its codec data.
    if len(raw) < 16:
        raise UnityFSError("Blocks Info is shorter than its 16-byte hash")
    payload = raw[16:]
    if compression == 0:
        decoded = payload
    elif compression in (2, 3):
        try:
            import lz4.block
        except ImportError as exc:
            raise UnityFSError("LZ4 support missing; install with: py -m pip install lz4") from exc
        try:
            decoded = lz4.block.decompress(payload, uncompressed_size=expected_size)
        except Exception as exc:
            raise UnityFSError(f"LZ4 Blocks Info decompression failed: {exc}") from exc
    elif compression == 1:
        raise UnityFSError("LZMA Blocks Info is not implemented by this probe")
    else:
        raise UnityFSError(f"unsupported Blocks Info compression code: {compression}")
    if len(decoded) != expected_size:
        raise UnityFSError(
            f"Blocks Info size mismatch: expected {expected_size}, got {len(decoded)}"
        )
    return decoded


def parse_blocks_info(decoded: bytes) -> dict:
    r = Reader(decoded)
    block_count = r.u32()
    if block_count > MAX_RECORDS:
        raise UnityFSError("unreasonable data block count")
    blocks = []
    for index in range(block_count):
        unpacked_size = r.u32()
        packed_size = r.u32()
        flags = r.u16()
        code = flags & 0x3F
        blocks.append({
            "index": index,
            "uncompressed_size": unpacked_size,
            "compressed_size": packed_size,
            "flags_hex": f"0x{flags:04X}",
            "compression_code": code,
            "compression": COMPRESSION.get(code, "unknown"),
        })

    node_count = r.u32()
    if node_count > MAX_RECORDS:
        raise UnityFSError("unreasonable node count")
    nodes = []
    for index in range(node_count):
        offset = r.u64()
        size = r.u64()
        flags = r.u32()
        path = r.cstring()
        nodes.append({
            "index": index,
            "offset": offset,
            "size": size,
            "flags_hex": f"0x{flags:08X}",
            "path": path,
        })

    return {
        "data_block_count": block_count,
        "node_count": node_count,
        "blocks": blocks,
        "nodes": nodes,
        "unparsed_bytes": len(decoded) - r.pos,
    }


def inspect(path: Path) -> dict:
    data = path.read_bytes()
    header = read_unityfs_header(data)
    start = header["blocks_info_offset"]
    end = start + header["compressed_blocks_info_size"]
    raw = data[start:end]
    decoded = decode_blocks_info(
        raw,
        header["uncompressed_blocks_info_size"],
        header["blocks_info_compression_code"],
    )
    table = parse_blocks_info(decoded)

    total_compressed = sum(x["compressed_size"] for x in table["blocks"])
    total_uncompressed = sum(x["uncompressed_size"] for x in table["blocks"])
    return {
        "path": str(path),
        **{k: v for k, v in header.items() if k not in ("blocks_info_offset", "header_size")},
        "blocks_info_hash_hex": raw[:16].hex(),
        "data_blocks_compressed_total": total_compressed,
        "data_blocks_uncompressed_total": total_uncompressed,
        "blocks_info": table,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Read UnityFS Blocks Info metadata (no asset extraction).")
    parser.add_argument("input", type=Path, help="UnityFS bundle file or directory")
    parser.add_argument("-o", "--output", type=Path, help="write JSON report")
    args = parser.parse_args()

    paths = [args.input] if args.input.is_file() else sorted(args.input.rglob("*"))
    paths = [p for p in paths if p.is_file()]
    results, errors = [], []
    for path in paths:
        try:
            results.append(inspect(path))
        except (OSError, UnityFSError) as exc:
            errors.append({"path": str(path), "error": str(exc)})

    report = {
        "tool": "Cuphead3DS UnityFS Blocks Info reader",
        "version": "0.1.0",
        "files_scanned": len(paths),
        "parsed": len(results),
        "errors": len(errors),
        "compression_summary": {},
        "bundles": results,
        "errors_detail": errors,
        "notes": [
            "Metadata only: no bundle data blocks are decompressed or extracted.",
            "Per-data-block compression is reported from each block's flags.",
            "A successful parse validates the Blocks Info table, not Unity asset decoding.",
        ],
    }
    from collections import Counter
    report["compression_summary"] = dict(Counter(
        block["compression"] for item in results for block in item["blocks_info"]["blocks"]
    ))
    encoded = json.dumps(report, indent=2, ensure_ascii=False)
    if args.output:
        args.output.write_text(encoded + "\n", encoding="utf-8")
    else:
        print(encoded)
    print(f"Parsed {len(results)}/{len(paths)} bundle(s); errors: {len(errors)}", file=sys.stderr)
    return 0 if results and not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
