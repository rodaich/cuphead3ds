"""Decode a verified title AudioClip offline, without substituting its samples."""
from hashlib import file_digest, sha256
import json
from pathlib import Path
from functools import partial
import stat

from .cuphead_audio_pcm import AudioPCMError, decode_clip_resource, demand, dimensions
from .cuphead_bundle_texture_payload import MAX_BUNDLE_FILE, _stamp, read_payload_bundle
from .cuphead_title_bundle_routes import SAFE_NAME, emit_native
from .cuphead_stage_forest_binding import exclusive_write
from .cuphead_pcm_disk_catalog import block_digests, emit_pcm_catalog

_AUDIO_BUNDLE_READER=partial(read_payload_bundle,resource_kind="audio")


def extract_clip(root,row,loader=_AUDIO_BUNDLE_READER):
    """Return bounded PCM16 from the routed AudioClip and its exact CAB sibling.

    This is an offline conversion primitive, not a runtime or playback proof.
    The row must come from original AssetBundle manifest/typed PPtr resolution.
    """
    root=Path(root)
    name=row.get("bundle")
    demand(row.get("kind")=="AudioClip" and type(name) is str and len(name)<=320 and
           name.isascii() and name.replace("_","a").isalnum() and root.is_dir() and
           root.resolve(strict=True)==root,"unverified_title_pcm_route")
    path=root/name
    key,cab,pid=row.get("key"),row.get("cab"),row.get("path_id")
    demand(type(key) is str and SAFE_NAME.fullmatch(key) and type(cab) is str and cab and
           type(pid) is int and pid and path.is_file() and not path.is_symlink() and
           path.resolve(strict=True)==path,"unverified_title_pcm_route")
    before=path.stat(follow_symlinks=False)
    demand(stat.S_ISREG(before.st_mode) and type(row.get("bytes")) is int and
           0<before.st_size==row["bytes"]<=MAX_BUNDLE_FILE,"unverified_title_pcm_route")
    stamp=_stamp(before)

    def digest():
        with path.open("rb") as source:
            return file_digest(source,"sha256").hexdigest()

    def verify(members,read_companion):
        owner=members.get(cab)
        clip=owner.objects.get(pid) if owner is not None else None
        demand(clip is not None and clip.path_id==pid and clip.assets_file is owner and
               clip.type.name=="AudioClip","unverified_title_pcm_clip")
        fields=clip.read_typetree(check_read=True)
        return decode_clip_resource(fields,lambda name,offset,size:read_companion(cab,name,offset,size),
                                    max_resource=32<<20,max_pcm=64<<20)

    try:
        current=digest()
        demand(current==row["sha256"] and _stamp(path.stat(follow_symlinks=False))==stamp,
               "unverified_title_pcm_bundle")
        pcm=loader(path,stamp,verify)
        demand(digest()==current and _stamp(path.stat(follow_symlinks=False))==stamp,
               "unverified_title_pcm_bundle")
        return pcm
    except (OSError,KeyError,IndexError):
        raise AudioPCMError("unverified_title_pcm_bundle") from None

def music_catalog(rows,entries):
    exact=emit_native(({"loader":0x020003b2,"rows":()},
                       {"loader":0x020003af,"rows":rows}),pcm_companion=True)
    lines=['#include "cuphead_title_music_pcm.h"']
    lines.extend(f'extern const CupStagePcmDiskCatalog {entry["symbol"]};' for entry in entries)
    lines.append('static const CupTitleMusicPcmTrack tracks[]={')
    lines.extend('    {"'+entry["file"]+'",&'+entry["symbol"]+'},' for entry in entries)
    lines.extend(('};',f'const CupTitleMusicPcmCatalog cup_original_title_music_pcm={{&pcm_sources,tracks,{len(entries)}u}};'))
    return exact+("\n".join(lines)+"\n").encode("ascii")


def pack_music(root,rows,directory,decode=extract_clip):
    """Emit only into a fresh private directory; preserve original title order."""
    demand(0<len(rows)<=64,"unverified_title_pcm_catalog")
    directory.mkdir(mode=0o700,exist_ok=False)
    created=[]
    entries=[]
    total=0
    try:
        for ordinal,row in enumerate(rows):
            pcm=decode(root,row)
            dimensions(pcm.rate,pcm.channels)
            demand(type(pcm.frames) is int and row.get("kind")=="AudioClip" and
                   type(pcm.data) is bytes and 0<len(pcm.data)<=64<<20 and
                   len(pcm.data)==pcm.frames*pcm.channels*2 and
                   total+len(pcm.data)<=256<<20,"invalid_title_pcm_extent")
            name=f"music-{ordinal:04}.pcm16"
            output=directory/name
            created.append(output)
            exclusive_write(output,pcm.data)
            blocks=tuple(block_digests(pcm))
            compiled=f"music-{ordinal:04}.c"
            prefix=f"title_music_{ordinal:04}"
            symbol=f"cup_{prefix}_pcm_catalog"
            catalog_path=directory/compiled
            created.append(catalog_path)
            clip=dict(first_block=0,block_count=len(blocks),rate=pcm.rate,
                      channels=pcm.channels,frames=pcm.frames)
            exclusive_write(catalog_path,emit_pcm_catalog(len(pcm.data),(clip,),blocks,prefix,symbol))
            entries.append(dict(ordinal=ordinal,file=name,compiled=compiled,symbol=symbol,
                                block_count=len(blocks),bundle_sha256=row["sha256"],
                                cab=row["cab"],path_id=row["path_id"],key=row["key"],location=row["location"],
                                channels=pcm.channels,rate=pcm.rate,frames=pcm.frames,
                                bytes=len(pcm.data),sha256=sha256(pcm.data).hexdigest()))
            total+=len(pcm.data)
        compiled_bank=directory/"music-catalog.c"
        created.append(compiled_bank)
        exclusive_write(compiled_bank,music_catalog(rows,entries))
        receipt=directory/"music.json"
        created.append(receipt)
        exclusive_write(receipt,json.dumps(dict(schema="cuphead-title-pcm16-v2",entries=entries),
                                             ensure_ascii=True).encode("ascii")+b"\n")
    except BaseException:
        for file in created:
            file.unlink(missing_ok=True)
        directory.rmdir()
        raise
    return len(entries)
