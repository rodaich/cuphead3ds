"""Prepare a private Root Pack PCM16 bank from its exact serialized clip PPtrs."""
import argparse
from contextlib import redirect_stderr, redirect_stdout
from hashlib import file_digest, sha256
import io
import json
import os
from pathlib import Path

from .cuphead_audio_pcm import MAX_PCM_BYTES, dimensions
from .cuphead_levels_private_data import exclusive_write
from .cuphead_stage_audio_links import decode_source_clip, need, validated_source

MAX_TOTAL_PCM_BYTES=64<<20
ARCHIVE="root-pack-audio.pcm16"
CATALOG="root-pack-audio.json"
NATIVE="root-pack-audio.inc"
RESTORE="root-pack-audio-restore.inc"
FRAMES_PER_BLOCK=4096


def clip_requests(rows):
    # This exact scope key is the join key with the verified mixed asset
    # table. The PCM bank does not invent a mixer ID or play missing clips.
    index={}
    for row in rows:
        clip=row.clip
        if clip.status=="explicit_null":
            need(clip.target is None,"stage_pcm_noncanonical_null")
        else:
            need(clip.status in {"resolved_local","resolved_external"} and
                 type(clip.target) is tuple and len(clip.target)==3 and clip.target[2]=="AudioClip",
                 "stage_pcm_unverified_clip_link")
            index.setdefault(clip.target,None)
    need(index,"stage_pcm_no_verified_clips")
    return tuple(index)


def native_catalog(end,entries,blocks):
    lines=['/* PRIVATE: compile only with the matching original clip bank. */',
           '#include "cuphead_stage_pcm_file_3ds.h"',
           "static const CupStagePcmDiskBlock root_pack_audio_blocks[]={"]
    for offset,size,frames,digest in blocks:
        hexes=",".join(f"0x{n:02x}u" for n in bytes.fromhex(digest))
        lines.append(f"    {{{offset}u,{size}u,{frames}u,{{{hexes}}}}},")
    lines.extend(("};","static const CupStagePcmDiskClip root_pack_audio_clips[]={"))
    for clip in entries:
        line=",".join(f"{clip[key]}u" for key in ("first_block","block_count","rate","channels","frames"))
        lines.append("    {"+line+"},")
    lines.extend(("};","const CupStagePcmDiskCatalog cup_root_pack_pcm_catalog={",
                  f"    {end}u,{len(blocks)}u,{len(entries)}u,root_pack_audio_blocks,root_pack_audio_clips",
                  "};",""))
    return "\n".join(lines).encode("ascii")


def pack(rows,resolver,directory,verify_scene=None,restore=None):
    keys=clip_requests(rows)
    directory.mkdir(mode=0o700,exist_ok=False)
    output,catalog,compiled,restored=(directory/ARCHIVE,directory/CATALOG,directory/NATIVE,directory/RESTORE)
    entries,blocks=[],[]
    end=0
    try:
        with os.fdopen(os.open(output,os.O_CREAT|os.O_EXCL|os.O_WRONLY|getattr(os,"O_BINARY",0),0o600),"wb") as bank:
            for key in keys:
                pcm=decode_source_clip(key,resolver)
                dimensions(pcm.rate,pcm.channels)
                expected=pcm.frames*pcm.channels*2
                need(type(pcm.frames) is int and type(pcm.data) is bytes and
                     0<expected==len(pcm.data)<=MAX_PCM_BYTES and
                     end<=MAX_TOTAL_PCM_BYTES-expected,"stage_pcm_bad_frame_extent")
                need(bank.write(pcm.data)==expected,"stage_pcm_short_write")
                first=len(blocks)
                stride=pcm.channels*2
                for start in range(0,pcm.frames,FRAMES_PER_BLOCK):
                    count=min(FRAMES_PER_BLOCK,pcm.frames-start)
                    chunk=memoryview(pcm.data)[start*stride:(start+count)*stride]
                    blocks.append((end+start*stride,len(chunk),count,sha256(chunk).hexdigest()))
                entries.append({"clip":key,"offset":end,"bytes":expected,"rate":pcm.rate,
                                "channels":pcm.channels,"frames":pcm.frames,
                                "first_block":first,"block_count":len(blocks)-first,
                                "sha256":sha256(pcm.data).hexdigest()})
                end+=expected
        if verify_scene is not None:
            verify_scene()
        exclusive_write(compiled,native_catalog(end,entries,blocks))
        links=()
        if restore is not None:
            from .cuphead_stage_audio_plan import c_source
            exclusive_write(restored,c_source(restore,len(keys)))
            links=restore[2]
        exclusive_write(catalog,json.dumps({"schema":2,"build_index":12,
                        "encoding":"interleaved_pcm16le","bytes":end,"entries":entries,
                        "restore_asset_keys":links},
                        ensure_ascii=True,separators=(",",":")).encode("ascii"))
    except BaseException:
        for path in (output,catalog,compiled,restored):
            path.unlink(missing_ok=True)
        directory.rmdir()
        raise
    return {"status":"verified_original_root_pack_pcm16_archive","clips":len(entries),
            "payload_bytes":end,"authored_restore_rows":len(restore[1]) if restore else 0,
            "covers_hardware_playback":False,"covers_mixing":False}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("installation",type=Path)
    p.add_argument("private_world_plan",type=Path)
    p.add_argument("--private-output-dir",required=True,type=Path,
                   help="Fresh directory in a private parent (Windows inherits its ACL)")
    a=p.parse_args(argv)
    stage="source_clip_links"
    try:
        with redirect_stderr(io.StringIO()),redirect_stdout(io.StringIO()):
            world=json.loads(a.private_world_plan.read_text(encoding="utf-8"))
            rows,resolver=validated_source(a.installation,world)
            from .cuphead_stage_audio_curve_source import build_private_curve_plan
            from .cuphead_stage_audio_plan import compile_plan
            stage="complete_audio_restore_plan"
            curves=build_private_curve_plan(a.installation)
            restored=compile_plan(world,rows,curves,clip_requests(rows))
            stage="pcm16_decode_or_write"
            def verify_scene():
                path=resolver.data/"level12"
                need(path.is_file() and not path.is_symlink(),"stage_pcm_unverified_scene")
                with path.open("rb") as source:
                    need(file_digest(source,"sha256").hexdigest()==world.get("serialized_sha256"),
                         "stage_pcm_changed_scene")
            summary=pack(rows,resolver,a.private_output_dir,verify_scene,restored)
    except Exception:
        print(json.dumps({"status":"original_root_pack_pcm16_archive_unverified","stage":stage}))
        return 1
    print(json.dumps(summary,sort_keys=True))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
