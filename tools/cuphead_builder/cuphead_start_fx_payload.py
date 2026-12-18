"""Package the authentic encoded mip chains for the ordered opening texture bank.

The output is private builder data, not GPU-ready texels. Decoding/paging is
separate; neither the archive nor the catalog includes a renderer fallback.
"""
from binascii import crc_hqx
from hashlib import sha256
import os
from pathlib import Path
import re
import stat

from .cuphead_bundle_texture_payload import _stamp,read_payload_bundle,MAX_BUNDLE_FILE
from .cuphead_original_boot_scene import file_sha
from .cuphead_prefab_pica_textures import _level_bytes,_payload,MAX_ATLAS_PAYLOAD
from .cuphead_start_fx_order import emit_plan,need
from .cuphead_start_fx_sampler_source import settings
from .cuphead_start_fx_source import data_directory

MAX_ARCHIVE=768 << 20

# Unity 2017 standalone encoded layout, not the renderer's decoder whitelist.
# See Unity 2017.4 TextureFormat docs and Microsoft Direct3D BC block sizes.
LINEAR={1:1,2:2,3:3,4:4,5:4,7:2,9:2,13:2,14:4,15:2,16:4,17:8,
        18:4,19:8,20:16,22:4,62:2,63:1}
BC={10:8,12:16,24:16,25:16,26:8,27:16}
LAYOUT={**{fmt:(1,n) for fmt,n in LINEAR.items()},**{fmt:(4,n) for fmt,n in BC.items()}}

UNITY_DXT5_CRUNCH=29
SUPPORTED_STORAGE=set(LAYOUT)|{UNITY_DXT5_CRUNCH}


def crunch_chain(tree,width,height,mips,companion):
    # Unity Crunch uses the CRN packed big-endian header, not concatenated
    # BC3 mip blocks. Palettes, tables and levels stay intact together.
    # https://github.com/Perfare/AssetStudio/blob/master/Texture2DDecoderNative/unitycrunch/crn_defs.h
    def check(ok,phase):
        if not ok:
            raise ValueError("start_fx_crunch_"+phase)
    inline=tree.get("image data",tree.get("image_data"))
    stream=tree.get("m_StreamData")
    check(type(inline) is bytes and type(stream) is dict,"byte_span")
    n=len(inline) if inline else stream.get("size")
    check(type(n) is int and 74<n<=MAX_ATLAS_PAYLOAD,"byte_span")
    _,raw=_payload(tree,n,companion)
    check(type(raw) is bytes and len(raw)==n,"byte_span")
    data=memoryview(raw)
    def be(at,width):
        return int.from_bytes(data[at:at+width],"big")
    head=be(2,2)
    check(raw[:2]==b"Hx" and 70+4*mips<=head<n and be(6,4)==n and
          (be(12,2),be(14,2),be(16,1),be(17,1),be(18,1),be(19,2))==(width,height,mips,1,2,0)
          and max(width,height)<=4096,"header")
    check((crc_hqx(data[6:head],0xffff)^0xffff)==be(4,2) and
          (crc_hqx(data[head:],0xffff)^0xffff)==be(10,2),"crc")
    levels=tuple(be(70+4*i,4) for i in range(mips))
    check(head<=levels[0] and levels[-1]<n and all(a<b for a,b in zip(levels,levels[1:])),"layout")
    spans=[]
    for at in (33,41,49,57):
        off,sz,entries=be(at,3),be(at+3,3),be(at+6,2)
        if sz:
            check(0<entries<=8192 and head<=off<off+sz<=levels[0],"layout")
            spans.append((off,off+sz))
        else:
            check(not entries,"layout")
    off,sz=be(67,3),be(65,2)
    check(head<=off<off+sz<=levels[0],"layout")
    spans.append((off,off+sz))
    spans.sort()
    check(all(a[1]<=b[0] for a,b in zip(spans,spans[1:])),"layout")
    bc3=sum(_level_bytes(max(1,width>>i),max(1,height>>i),(4,16)) for i in range(mips))
    complete=tree.get("m_CompleteImageSize")
    check(type(complete) is int and complete in (n,bc3),"byte_span")
    # There is no separately addressable raw base mip in a CRN container.
    return raw,UNITY_DXT5_CRUNCH,0


class OpeningTextureFormat(ValueError):
    def __init__(self, formats):
        super().__init__("unsupported_unity_texture_format")
        self.formats=tuple(sorted(formats))


def encoded_chain(tree,obj,companion):
    width,height,mips,fmt=(tree.get(k) for k in ("m_Width","m_Height","m_MipCount","m_TextureFormat"))
    version=getattr(obj,"version",None)
    need(getattr(version,"major",None)==2017 and isinstance(obj.platform,int) and int(obj.platform) in (5,19))
    need(all(type(n) is int for n in (width,height,mips,fmt)) and
         1<=width<=16384 and 1<=height<=16384 and width*height<=64*1024**2 and
         1<=mips<=max(width,height).bit_length() and 0<fmt<128)
    need(type(tree.get("m_TextureDimension")) is int and tree["m_TextureDimension"]==2 and
         type(tree.get("m_ImageCount")) is int and tree["m_ImageCount"]==1 and
         not tree.get("m_MipsStripped") and not tree.get("m_PlatformBlob") and
         not tree.get("m_IsPreProcessed"))
    if fmt==UNITY_DXT5_CRUNCH:
        return crunch_chain(tree,width,height,mips,companion)
    if fmt not in LAYOUT:
        raise OpeningTextureFormat({fmt})
    layout=LAYOUT[fmt]
    lengths=[_level_bytes(max(1,width>>i),max(1,height>>i),layout) for i in range(mips)]
    expected=sum(lengths)
    need(0<expected<=MAX_ATLAS_PAYLOAD and type(tree.get("m_CompleteImageSize")) is int and
         tree["m_CompleteImageSize"]==expected)
    _,raw=_payload(tree,expected,companion)
    need(type(raw) is bytes and len(raw)==expected)
    if fmt==25:
        need(all(raw[i] for i in range(0,expected,16)))
    return raw,fmt,lengths[0]


def prepare_payload(player, source, order, output, *, loader=read_payload_bundle,bundle_root=None):
    """Write original bytes in the observed ordinal order and return a trusted catalog."""
    # Reuse the native plan's strict identity, order and shape checks.
    emit_plan(source,order)
    route=source["bundle_route"]
    need(type(route) is str and re.fullmatch(r"[a-zA-Z0-9_]{1,96}",route) is not None)
    bundles=(data_directory(player).resolve(strict=True)/"StreamingAssets"/"AssetBundles"
             if bundle_root is None else Path(bundle_root).absolute())
    bundle=bundles/route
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
                # Report only the bounded numeric set; never log private per-texture data.
                formats={members[cab].objects[pid].read().m_TextureFormat for cab,pid in order}
                need(all(type(f) is int and 0<f<128 for f in formats))
                if formats-SUPPORTED_STORAGE:
                    raise OpeningTextureFormat(formats-SUPPORTED_STORAGE)
                for cab,pid in order:
                    member=members[cab]
                    obj=member.objects[pid]
                    need(obj.path_id==pid and obj.assets_file is member and obj.type.name=="Texture2D")
                    tree=obj.read_typetree(check_read=True)
                    need(isinstance(tree,dict))
                    _,w,h,mips,_,_=by_id[cab,pid]
                    need((tree.get("m_Width"),tree.get("m_Height"),tree.get("m_MipCount"))==(w,h,mips))
                    raw,fmt,base_size=encoded_chain(
                        tree,obj,lambda name,off,n:read_companion(cab,name,off,n))
                    n=len(raw)
                    need(fmt in formats and 0<=base_size<=n<=MAX_ARCHIVE-offset and n>0 and
                         (base_size==0)==(fmt==UNITY_DXT5_CRUNCH))
                    need(stream.write(raw)==n)
                    rows.append(dict(offset=offset,bytes=n,base_bytes=base_size,format=fmt,
                                     sha256=sha256(raw).hexdigest()))
                    sampler=settings(tree)
                    if sampler is not None:
                        rows[-1]["sampler"]=sampler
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


def emit_payload_catalog(catalog, *, bc3=False):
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
             and 0<=base<=n<=MAX_ARCHIVE-offset and n>0 and 0<fmt<256
             and (base==0)==(fmt==UNITY_DXT5_CRUNCH)
             and re.fullmatch("[0-9a-f]{64}",h))
        lines.append(f"{{{lo}u,{n}u,{base}u,{fmt}u,{{"+
                     ",".join(f"0x{x:02x}" for x in bytes.fromhex(h))+"}}")
        offset+=n
    need(offset==catalog["bytes"])
    symbol="cup_original_screen_fx_bc3" if bc3 else "cup_original_screen_fx_payloads"
    need(not bc3 or all(r["format"]==12 for r in rows))
    return (
        '#include "cuphead_start_fx_payload.h"\n'
        'static const CupStartFxPayloadRow opening_mips[]={\n'+",\n".join(lines)+'\n};\n'
        f'const CupStartFxPayloadCatalog {symbol}={{'
        f'"{digest}",opening_mips,{len(rows)}u,{offset}u'+'};\n'
    )
