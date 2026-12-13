"""Package the authentic encoded mip chains for the ordered opening texture bank.

The output is private builder data, not GPU-ready texels. Decoding/paging is
separate; neither the archive nor the catalog includes a renderer fallback.
"""
from hashlib import sha256
import os
import re
import stat

from .cuphead_bundle_texture_payload import _stamp,read_payload_bundle,MAX_BUNDLE_FILE
from .cuphead_original_boot_scene import file_sha
from .cuphead_prefab_pica_textures import _read_encoded
from .cuphead_start_fx_order import emit_plan,need
from .cuphead_start_fx_source import data_directory

MAX_ARCHIVE=768 << 20


def prepare_payload(player, source, order, output, *, loader=read_payload_bundle):
    """Write original bytes in the observed ordinal order and return a trusted catalog."""
    # Reuse the native plan's strict identity, order and shape checks.
    emit_plan(source,order)
    route=source["bundle_route"]
    need(type(route) is str and re.fullmatch(r"[a-zA-Z0-9_]{1,96}",route) is not None)
    bundle=data_directory(player).resolve(strict=True)/"StreamingAssets"/"AssetBundles"/route
    need(bundle.resolve(strict=True)==bundle and not bundle.is_symlink())
    status=bundle.stat(follow_symlinks=False)
    stamp=_stamp(status)
    need(stat.S_ISREG(status.st_mode) and 0<status.st_size<=MAX_BUNDLE_FILE and
         file_sha(bundle)==source["bundle_sha"] and _stamp(bundle.stat(follow_symlinks=False))==stamp)
    by_id={tuple(r[4:]):r for r in source["textures"]}
    rows=[]
    offset=0
    with os.fdopen(os.open(output,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_BINARY",0),0o600),"wb") as stream:
        try:
            def visit(members,read_companion):
                nonlocal offset
                actual={(cab,pid) for cab,file in members.items() for pid,obj in file.objects.items()
                        if obj.type.name=="Texture2D"}
                need(actual==set(order))
                for cab,pid in order:
                    member=members[cab]
                    obj=member.objects[pid]
                    need(obj.path_id==pid and obj.assets_file is member and obj.type.name=="Texture2D")
                    tree=obj.read_typetree(check_read=True)
                    need(isinstance(tree,dict))
                    _,w,h,mips,_,_=by_id[cab,pid]
                    need((tree.get("m_Width"),tree.get("m_Height"),tree.get("m_MipCount"))==(w,h,mips))
                    _,raw,size,fmt,base_size=_read_encoded(
                        tree,obj,lambda name,off,n:read_companion(cab,name,off,n),atlas=True)
                    n=len(raw)
                    need(size==(w,h) and type(raw) is bytes and 0<base_size<=n<=MAX_ARCHIVE-offset
                         and n==tree["m_CompleteImageSize"])
                    need(stream.write(raw)==n)
                    rows.append(dict(offset=offset,bytes=n,base_bytes=base_size,format=fmt,
                                     sha256=sha256(raw).hexdigest()))
                    offset+=n
            loader(bundle,stamp,visit)
            need(len(rows)==len(order) and _stamp(bundle.stat(follow_symlinks=False))==stamp and
                 file_sha(bundle)==source["bundle_sha"] and _stamp(bundle.stat(follow_symlinks=False))==stamp)
            stream.flush()
        except BaseException:
            stream.close()
            output.unlink()
            raise
    return dict(schema=1,bundle_sha256=source["bundle_sha"],bytes=offset,rows=rows)


def emit_payload_catalog(catalog):
    """Compile expected lengths and hashes separately from untrusted SD bytes."""
    digest=catalog["bundle_sha256"]
    rows=catalog["rows"]
    need(catalog["schema"]==1 and re.fullmatch("[0-9a-f]{64}",digest)
         and 0<len(rows)<=4096)
    lines=[]
    offset=0
    for row in rows:
        lo,n,base,fmt=(row[k] for k in ("offset","bytes","base_bytes","format"))
        h=row["sha256"]
        need(all(type(v) is int for v in (lo,n,base,fmt)) and lo==offset
             and 0<base<=n<=MAX_ARCHIVE-offset and 0<fmt<256
             and re.fullmatch("[0-9a-f]{64}",h))
        lines.append(f"{{{lo}u,{n}u,{base}u,{fmt}u,{{"+
                     ",".join(f"0x{x:02x}" for x in bytes.fromhex(h))+"}}")
        offset+=n
    need(offset==catalog["bytes"])
    return (
        '#include "cuphead_start_fx_payload.h"\n'
        'static const CupStartFxPayloadRow opening_mips[]={\n'+",\n".join(lines)+'\n};\n'
        'const CupStartFxPayloadCatalog cup_original_screen_fx_payloads={'
        f'"{digest}",opening_mips,{len(rows)}u,{offset}u'+'};\n'
    )
