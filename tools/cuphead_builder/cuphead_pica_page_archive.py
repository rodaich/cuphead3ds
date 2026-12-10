"""Private packed atlas archive plus separate trusted runtime page catalog."""
from dataclasses import dataclass, field
from hashlib import sha256
import os

try:
    from .cuphead_pica_texture import _byte_count, PicaRgba8
    from .cuphead_prefab_pica_textures import prepare_atlas_pages
    from .cuphead_pica_atlas_pages import plan as plan_atlas
except ImportError:
    from cuphead_pica_texture import _byte_count, PicaRgba8
    from cuphead_prefab_pica_textures import prepare_atlas_pages
    from cuphead_pica_atlas_pages import plan as plan_atlas

MAX_BYTES=1 << 29
MAX_ROWS=4096


class PageArchiveError(ValueError):
    pass


def need(ok,reason):
    if not ok:
        raise PageArchiveError(reason)


@dataclass(frozen=True)
class PageRow:
    key: tuple = field(repr=False)
    width: int
    height: int
    offset: int
    length: int
    digest: bytes = field(repr=False)


def keyed(key,n):
    need(type(key) is tuple and len(key)==n and
         all(type(v) is int and 0<=v<=0xffffffff for v in key) and key[0] and
         (key[1] or key[2]) and (n==3 or key[3]<256),"invalid_private_pica_archive_key")
    return key


def write_archive(path,pages):
    """Write sorted checked texels; return metadata for the trusted native catalog.

    Keep both artifacts private. Archive bytes never supply their expected
    digests, namespace, dimensions, or placement to the runtime.
    """
    rows=[]
    offset=0
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_BINARY",0),0o600),"wb") as stream:
        try:
            for key,payload in pages:
                keyed(key,4)
                need((not rows or rows[-1].key<key) and len(rows)<MAX_ROWS,
                     "invalid_private_pica_archive_order")
                need(type(payload) is PicaRgba8 and type(payload.payload) is bytes,
                     "invalid_private_pica_archive_page")
                n=_byte_count(payload.width,payload.height)
                need(len(payload.payload)==n and offset<=MAX_BYTES-n,
                     "invalid_private_pica_archive_page_extent")
                need(stream.write(payload.payload)==n,"private_pica_archive_write_refused")
                rows.append(PageRow(key,payload.width,payload.height,offset,n,sha256(payload.payload).digest()))
                offset+=n
            need(rows,"empty_private_pica_archive")
            stream.flush()
        except BaseException:
            stream.close()
            path.unlink()
            raise
    return tuple(rows)


def write_original_atlas_archive(path,textures,resolver,bundle_source=None,*,observe_page=None):
    """Pack original linked texture identities to the already allocated file/key namespace."""
    def items():
        for base_key,identity,dimensions in textures:
            keyed(base_key,3)
            _,pages=prepare_atlas_pages(identity,dimensions,resolver,bundle_source)
            wanted=plan_atlas(*dimensions)
            count=0
            for i,(page,data) in enumerate(pages):
                need(i<len(wanted) and page==wanted[i] and
                     (data.width,data.height)==page.source_rect[2:],
                     "unverified_private_pica_archive_geometry")
                key=(*base_key,i)
                yield key,data
                if observe_page is not None:
                    observe_page(key,page)
                count+=1
            need(count==len(wanted),"unverified_private_pica_archive_coverage")
    return write_archive(path,items())


def c_catalog(rows):
    """Render catalog rows to be compiled into the caller's private native build."""
    def values(v):
        return "{" + ",".join(str(n)+"u" for n in v) + "}"
    need(rows and all(type(row) is PageRow for row in rows),"invalid_private_pica_archive_catalog")
    return "{\n"+",\n".join("{"+values(row.key)+","+str(row.width)+"u,"+str(row.height)+"u,"
                           +str(row.offset)+"u,"+str(row.length)+"u,"+values(row.digest)+"}"
                           for row in rows)+"\n}"
