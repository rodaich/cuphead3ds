"""Pack checked original opening BC3 frames into private PICA200 textures.

Supports complete, one-level PICA-sized textures only. No resizing,
padding, row flipping, sampler substitution or use by the renderer here.
"""
from hashlib import sha256
import os
from pathlib import Path
import re
import stat

from .cuphead_bundle_texture_payload import _stamp
from .cuphead_pica_page_archive import PageRow,c_catalog,write_archive
from .cuphead_pica_texture import PicaTextureError,_byte_count,pack_decoded_rgba8
from .cuphead_prefab_pica_textures import _level_bytes
from .cuphead_start_fx_order import emit_plan
from .cuphead_start_fx_payload import emit_payload_catalog

FX_NAMESPACE=0x46584331


class OpeningPicaError(ValueError):
    """Fixed safe status without any source asset identity."""


def check(ok,phase):
    if not ok:
        raise OpeningPicaError(phase)


def decode_frame(raw,w,h):
    from PIL import Image

    check(type(raw) is bytes and len(raw)==_level_bytes(w,h,(4,16)),"fx_pica_bc3_extent")
    try:
        # Match UnityPy's DXT5 decoder without its convenience row flip.
        # GPU coordinate/sampler conventions still require the real draw path.
        return Image.frombytes("RGBA",(w,h),raw,"bcn",3)
    except (ValueError,OSError):
        raise OpeningPicaError("fx_pica_bc3_decode") from None


def pack(archive,source,order,bc3_catalog,output,*,decode=decode_frame):
    """Produce immutable one-page-per-original-ordinal texels in GPU order."""
    emit_plan(source,order)
    emit_payload_catalog(bc3_catalog,bc3=True)
    check(bc3_catalog["bundle_sha256"]==source["bundle_sha"] and
          len(bc3_catalog["rows"])==len(order),"fx_pica_catalog_unverified")
    shape={tuple(r[4:]):r[1:4] for r in source["textures"]}
    sizes=[]
    for origin in order:
        w,h,mips=shape[origin]
        check(mips==1,"fx_pica_mip_chain_requires_specialization")
        try:
            _byte_count(w,h)
        except PicaTextureError:
            raise OpeningPicaError("fx_pica_shape_requires_paging") from None
        sizes.append((w,h))

    flags=os.O_RDONLY|getattr(os,"O_BINARY",0)|getattr(os,"O_NOFOLLOW",0)
    check(not Path(archive).is_symlink(),"fx_pica_catalog_unverified")
    with os.fdopen(os.open(archive,flags),"rb") as file:
        initial=os.fstat(file.fileno())
        check(stat.S_ISREG(initial.st_mode) and initial.st_size==bc3_catalog["bytes"],
              "fx_pica_catalog_unverified")
        def pages():
            for i,(row,(w,h)) in enumerate(zip(bc3_catalog["rows"],sizes),1):
                n=_level_bytes(w,h,(4,16))
                check(row["bytes"]==row["base_bytes"]==n and row["offset"]==file.tell(),
                      "fx_pica_bc3_extent")
                raw=file.read(n)
                check(len(raw)==n and sha256(raw).hexdigest()==row["sha256"],"fx_pica_bc3_hash")
                yield (FX_NAMESPACE,i,0,0),pack_decoded_rgba8(decode(raw,w,h),authored_size=(w,h))
            check(file.tell()==initial.st_size and not file.read(1) and
                  _stamp(os.fstat(file.fileno()))==_stamp(initial),"fx_pica_bc3_hash")
        return write_archive(output,pages())


def emit_catalog(bundle_sha,rows):
    check(type(bundle_sha) is str and re.fullmatch("[0-9a-f]{64}",bundle_sha) and
          all(type(r) is PageRow and r.key==(FX_NAMESPACE,i,0,0) for i,r in enumerate(rows,1)),
          "fx_pica_catalog_unverified")
    return (
        '#include "cuphead_start_fx_pica.h"\n'
        'static const CupPicaArchiveRow opening_pages[]='+c_catalog(rows)+';\n'
        'const CupStartFxPicaCatalog cup_original_screen_fx_pica={'
        f'"{bundle_sha}",opening_pages,{len(rows)}u'+'};\n'
    )
