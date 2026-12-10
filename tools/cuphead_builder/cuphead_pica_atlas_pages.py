"""Lossless base-level paging of exact decoded original atlas scanlines.

Page coordinates are in the source's serialized scanline basis. Cores form
an exact partition of the requested rectangle; page storage includes only
source pixels. Neither Unity UV orientation nor sampler state is decided here.
"""
from dataclasses import dataclass, field

try:
    from .cuphead_pica_texture import pack_rgba8
except ImportError:
    from cuphead_pica_texture import pack_rgba8

MAX_SOURCE_EDGE=4096
MAX_SOURCE_PIXELS=1<<24
MAX_PAGES=256
MAX_PAGE_EDGE=1024
MAX_HALO=8


class AtlasPageError(ValueError):
    """Fixed privacy-safe status."""


def need(ok,status):
    if not ok:
        raise AtlasPageError(status)


def supported_source(width,height):
    return (type(width) is int and type(height) is int
            and 8<=width<=MAX_SOURCE_EDGE and 8<=height<=MAX_SOURCE_EDGE
            and width*height<=MAX_SOURCE_PIXELS)


@dataclass(frozen=True)
class AtlasPage:
    source_rect: tuple = field(repr=False)
    core_rect: tuple = field(repr=False)
    sampling_halo: int
    clipped_halo_lrtb: tuple = field(repr=False)


def _axis(length,start,end,halo):
    span_max=min(MAX_PAGE_EDGE,1 << (length.bit_length()-1))
    wanted=(min(length,end+halo)-max(0,start-halo))-1
    span=min(span_max,max(8,1 << wanted.bit_length(),1 << (2*halo).bit_length()))
    need(span>2*halo or span==length,"unsupported_atlas_page_halo")
    core_span=span if span==length else span-2*halo
    begin=start
    while begin<end:
        stop=min(end,begin+core_span)
        page=max(0,min(begin-halo,length-span))
        left,right=begin-page,page+span-stop
        need(left>=min(halo,begin) and right>=min(halo,length-stop),
             "unverified_atlas_page_coverage")
        yield (page,span,begin,stop-begin,max(0,halo-left),max(0,halo-right))
        begin=stop


def plan(width,height,*,region=None,halo=1):
    """Region is a verified integer pixel box in decoded scanline coordinates.

    Without a region, returns full-texture paging; use this when only the
    original logical atlas rectangle is known, not its final scanline/UV
    orientation. Halo duplicates exact adjacent source pixels. Missing halo
    at true source boundaries is documented, never padded or wrapped.
    """
    need(supported_source(width,height),"unsupported_atlas_source_dimensions")
    need(type(halo) is int and 0<=halo<=MAX_HALO,"unsupported_atlas_page_halo")
    if region is None:
        region=(0,0,width,height)
    need(type(region) is tuple and len(region)==4 and all(type(x) is int for x in region),
         "unverified_atlas_scanline_region")
    x,y,w,h=region
    need(0<=x<width and 0<=y<height and 0<w<=width-x and 0<h<=height-y,
         "unverified_atlas_scanline_region")
    xs,ys=tuple(_axis(width,x,x+w,halo)),tuple(_axis(height,y,y+h,halo))
    need(len(xs)*len(ys)<=MAX_PAGES,"atlas_page_count_limit")
    return tuple(AtlasPage((px,py,pw,ph),(cx,cy,cw,ch),halo,(ml,mr,mt,mb))
                 for py,ph,cy,ch,mt,mb in ys for px,pw,cx,cw,ml,mr in xs)


def tiles(width,height,rgba,*,region=None,halo=1):
    """Yield (page, exact GPU_RGBA8 bytes) without retaining all native pages."""
    planned=plan(width,height,region=region,halo=halo)
    need(type(rgba) is bytes and len(rgba)==width*height*4,"invalid_atlas_scanline_buffer")
    for page in planned:
        x,y,w,h=page.source_rect
        # Slice complete source scanlines; no fabricated edge pixels, channel
        # adjustments, flip, or interpolation.
        scanlines=b"".join(rgba[(j*width+x)*4:(j*width+x+w)*4] for j in range(y,y+h))
        native=pack_rgba8(w,h,scanlines)
        yield page,native
