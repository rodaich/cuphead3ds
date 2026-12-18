"""Validate the extended, icon-bearing 3DSX produced by the preview build."""
from pathlib import Path
from struct import unpack_from
import sys


def check(blob):
    def require(ok, message):
        if not ok:
            raise ValueError(message)

    require(len(blob) >= 68, "truncated header")
    magic, h, r, version, flags, code, ro, data, bss, icon, size, rom = unpack_from("<4sHH9I", blob)
    require((magic, h, r, version, flags) == (b"3DSX", 44, 8, 0, 0), "unsupported preview header")
    require(code and bss <= data and not ((code | ro | data) & 3), "invalid segment sizes")
    require(not rom and size == 0x36C0 and icon + size == len(blob)
            and blob[icon:icon+4] == b"SMDH", "invalid preview icon or file length")
    pos = h + 3*r + code + ro + data - bss
    counts = unpack_from("<6I", blob, h)
    require(pos + 4*sum(counts) == icon, "relocation table length mismatch")
    for index, count in enumerate(counts):
        limit = (code, ro, data)[index // 2]
        cursor = 0
        for _ in range(count):
            skip, patch = unpack_from("<HH", blob, pos)
            pos += 4
            cursor += 4*(skip + patch)
            require(cursor <= limit, "relocation outside segment")
    return sum(counts)


def regression(blob):
    for name, offset, replacement in (
        ("magic", 0, b"BAD!"), ("header", 4, b"\\0\\0"),
        ("bss", 28, b"\\xff"*4), ("icon", len(blob)-0x36C0, b"BAD!"),
        ("count", 44, b"\\xff"*4),
        ("range", len(blob)-0x36C0-4*check(blob), b"\\xff"*4),
    ):
        damaged = bytearray(blob)
        damaged[offset:offset+len(replacement)] = replacement
        try:
            check(damaged)
        except ValueError:
            continue
        raise AssertionError("accepted damaged " + name)


if __name__ == "__main__":
    image = Path(sys.argv[1]).read_bytes()
    entries = check(image)
    regression(image)
    print(f"Preview verified: {len(image)} bytes, {entries} relocation records, 6 bad inputs rejected")
