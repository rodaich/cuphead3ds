"""Emit trusted native descriptors for immutable, private PCM16 payloads."""

from hashlib import sha256

FRAMES_PER_BLOCK=4096


def block_digests(pcm,offset=0):
    stride=pcm.channels*2
    data=memoryview(pcm.data)
    for start in range(0,pcm.frames,FRAMES_PER_BLOCK):
        frames=min(FRAMES_PER_BLOCK,pcm.frames-start)
        chunk=data[start*stride:(start+frames)*stride]
        yield (offset+start*stride,len(chunk),frames,sha256(chunk).hexdigest())


def emit_pcm_catalog(end,entries,blocks,prefix,symbol):
    lines=['/* PRIVATE: compile only with the matching original clip bank. */',
           '#include "cuphead_stage_pcm_file_3ds.h"',
           f"static const CupStagePcmDiskBlock {prefix}_blocks[]={{"]
    for offset,size,frames,digest in blocks:
        hexes=",".join(f"0x{n:02x}u" for n in bytes.fromhex(digest))
        lines.append(f"    {{{offset}u,{size}u,{frames}u,{{{hexes}}}}},")
    lines.extend(("};",f"static const CupStagePcmDiskClip {prefix}_clips[]={{"))
    for clip in entries:
        line=",".join(f"{clip[key]}u" for key in ("first_block","block_count","rate","channels","frames"))
        lines.append("    {"+line+"},")
    lines.extend(("};",f"const CupStagePcmDiskCatalog {symbol}={{",
                  f"    {end}u,{len(blocks)}u,{len(entries)}u,{prefix}_blocks,{prefix}_clips",
                  "};",""))
    return "\n".join(lines).encode("ascii")
