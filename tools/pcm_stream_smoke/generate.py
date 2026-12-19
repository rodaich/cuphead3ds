"""Generate a short synthetic stereo PCM fixture, unrelated to game audio."""
import hashlib
import struct
import sys
from pathlib import Path

FRAMES = 1024
BLOCKS = 60
RATE = 24000


def generate(output):
    output.mkdir(parents=True, exist_ok=True)
    blocks = [bytes(FRAMES * 4)]
    for block in range(BLOCKS):
        # Quiet, phase-varying triangle waves with different left/right frequencies.
        samples = []
        for i in range(FRAMES):
            n = block * FRAMES + i
            for period in (120, 80):
                p = n % period
                samples.append((4 * min(p, period - p) - period) * 15)
        blocks.append(struct.pack("<" + "h" * len(samples), *samples))
    bank = b"".join(blocks)
    (output / "pcm-stream-fixture.pcm").write_bytes(bank)
    rows = []
    for i, block in enumerate(blocks):
        digest = ",".join(f"0x{b:02x}" for b in hashlib.sha256(block).digest())
        rows.append(f"  {{{i * len(block)}u,{len(block)}u,{FRAMES}u,{{{digest}}}}},")
    header = (
        '#pragma once\n#include "cuphead_stage_pcm_file_3ds.h"\n'
        f"#define FIXTURE_FRAMES {FRAMES}u\n#define FIXTURE_BLOCKS {BLOCKS}u\n"
        f"#define FIXTURE_RATE {RATE}u\n"
        "static const CupStagePcmDiskBlock blocks[] = {\n" + "\n".join(rows) + "\n};\n"
        f"static const CupStagePcmDiskClip clip = {{1u,{BLOCKS}u,{RATE}u,2u,{FRAMES*BLOCKS}u}};\n"
        f"static const CupStagePcmDiskCatalog catalog = {{{len(bank)}u,{len(blocks)}u,1u,blocks,&clip}};\n"
    )
    (output / "pcm_fixture.h").write_text(header, encoding="ascii")


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
