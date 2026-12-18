"""Split verified Sprite triangles across PICA atlas page cores.

The caller must supply *final*, original texture coordinates converted to
pixel-edge positions in the verified decoded scanline basis. Serialized
Sprite UV0, rectangle coordinates alone, flipped guesses, and shader sampler
assumptions are not valid inputs. Outputs remain in scanline basis (not GPU
sampler basis) and carry affine weights for each original triangle vertex.
"""
from dataclasses import dataclass, field
from fractions import Fraction
from math import isfinite

try:
    from .cuphead_pica_atlas_pages import need, plan
except ImportError:
    from cuphead_pica_atlas_pages import need, plan


@dataclass(frozen=True)
class PageVertex:
    scanline_uv: tuple = field(repr=False)
    weights: tuple = field(repr=False)


@dataclass(frozen=True)
class PageTriangle:
    page: int
    vertices: tuple = field(repr=False)


def _number(x):
    need(type(x) is int and abs(x) <= 4096 or type(x) is float and isfinite(x) and abs(x) <= 4096,
         "unverified_atlas_triangle_coordinate")
    return Fraction(x)


def _cross(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def _clip(poly,axis,edge,lower):
    out=[]
    for a,b in zip(poly[-1:]+poly[:-1],poly):
        av,bv=a[axis]-edge,b[axis]-edge
        ina,inb=(av>=0,bv>=0) if lower else (av<=0,bv<=0)
        if ina!=inb:
            ratio=av/(av-bv)
            out.append(tuple(x+ratio*(y-x) for x,y in zip(a,b)))
        if inb:
            out.append(b)
    return tuple(out)


def split_triangle(width,height,triangle,*,halo=1):
    """Return exact page-local triangular fragments in source winding order.

    Use barycentric weights to interpolate original positions/attributes before
    projection and any quantization. Normalized page coordinates include the
    page's real source halo. Distinct cores share boundaries, not positive
    area. The caller still needs separate proof for sampler orientation,
    texture identity, material state, and actual device rasterization.
    """
    pages=plan(width,height,halo=halo)
    need(type(triangle) is tuple and len(triangle)==3 and
         all(type(p) is tuple and len(p)==2 for p in triangle),
         "unverified_atlas_triangle_shape")
    uv=tuple(tuple(_number(x) for x in p) for p in triangle)
    need(all(0<=u<=width and 0<=v<=height for u,v in uv),
         "unverified_atlas_triangle_bounds")
    winding=_cross(*uv)
    # Zero-area UVs can still map a nonzero-area screen triangle. Do not drop
    # these as invisible or synthesize a page in this restricted adapter.
    need(winding!=0,"unsupported_atlas_degenerate_uv")
    original=tuple(p+tuple(Fraction(i==j) for j in range(3)) for i,p in enumerate(uv))
    result=[]
    area=0
    for ordinal,page in enumerate(pages):
        x,y,w,h=page.core_rect
        poly=original
        for axis,edge,lower in ((0,x,True),(0,x+w,False),(1,y,True),(1,y+h,False)):
            if not poly:
                break
            poly=_clip(poly,axis,edge,lower)
        px,py,pw,ph=page.source_rect
        for i in range(1,len(poly)-1):
            fan=(poly[0],poly[i],poly[i+1])
            signed=_cross(*fan)
            if not signed:
                continue
            need((signed>0)==(winding>0),"unverified_atlas_fragment_winding")
            area+=signed
            vertices=tuple(PageVertex(((p[0]-px)/pw,(p[1]-py)/ph),p[2:]) for p in fan)
            result.append(PageTriangle(ordinal,vertices))
    need(area==winding,"unverified_atlas_fragment_coverage")
    return tuple(result)


@dataclass(frozen=True)
class VerifiedPageSampling:
    """Private provider witness for an exact color-texture/material binding.

    The provider proves U increases with decoded scanline X on both sides.
    The flags encode V origin, not guessed defaults. Only an independently
    verified affine, in-range sample of this color plane is eligible; other
    UV-dependent shader behavior cannot be reproduced by this mapping.
    """
    binding_sha256: str = field(repr=False)
    texture_key: tuple
    unity_v_top: bool
    page_v_top: bool
    affine_color_only_verified: bool = False


@dataclass(frozen=True)
class SinglePageSpriteMesh:
    page_key: tuple
    local_xyz_words: tuple = field(repr=False)
    page_uv_words: tuple = field(repr=False)
    indices: tuple = field(repr=False)


def _unit_binary32(value):
    # Round exact nonnegative rational to binary32, ties to even, including
    # subnormal UVs. Avoid binary64 double rounding on a boundary.
    need(0<=value<=1, "unverified_atlas_page_coordinate")
    if not value:
        return 0
    n,d=value.numerator,value.denominator
    e=n.bit_length()-d.bit_length()
    below=(n < (d<<e)) if e>=0 else ((n<<-e) < d)
    if below:
        e-=1
    v,r=divmod(n << (23-max(-126,e)), d)
    v+=2*r>d or (2*r==d and v&1)
    return ((max(-126,e)+126)<<23)+v


def prepare_single_page_sprite(observation,expected,mesh,sampling,archive_geometry):
    """Build one page-local packet; preserve original vertices and triangles.

    Geometry records come from the verified matching private archive, not
    from the observer. A sprite spanning multiple cores requires the separate
    clipped-triangle path. No projection, tint, sampler setup or draw claim.
    """
    from .cuphead_sprite_uv_observation import accept_observed_sprite_uv
    observed=accept_observed_sprite_uv(observation,expected,mesh)
    return _prepare_bound_single_page_sprite(observed,expected.binding_sha256,mesh,sampling,archive_geometry)


def _prepare_bound_single_page_sprite(observed,binding_sha256,mesh,sampling,archive_geometry):
    # Both call paths verify the same source mesh beforehand, either directly
    # or as part of a paired title camera+sprite observation.
    from .cuphead_sprite_uv_observation import BoundSpriteUv,mesh_word
    import struct
    need(type(observed) is BoundSpriteUv and type(sampling) is VerifiedPageSampling and
         sampling.binding_sha256==binding_sha256 and
         type(sampling.unity_v_top) is bool and type(sampling.page_v_top) is bool and
         sampling.affine_color_only_verified is True, "unverified_atlas_sampling_basis")
    key=sampling.texture_key
    need(type(key) is tuple and len(key)==3 and
         all(type(x) is int and 0<=x<=0xffffffff for x in key) and key[0] and (key[1] or key[2]),
         "unverified_atlas_texture_identity")
    w,h=observed.dimensions
    indices=tuple(i for tri in observed.submesh_triangles for i in tri)
    need(len(indices)<=768 and len(observed.normalized_uv_words)<=768,
         "unsupported_atlas_pica_packet_size")
    def number(bits):
        return Fraction(struct.unpack("<f",struct.pack("<I",bits))[0])
    normalized=tuple(tuple(number(bits) for bits in uv) for uv in observed.normalized_uv_words)
    need(all(0<=u<=1 and 0<=v<=1 for u,v in normalized),"unsupported_atlas_out_of_range_uv")
    scan=tuple((u*w,(v if sampling.unity_v_top else 1-v)*h) for u,v in normalized)
    pages=plan(w,h)
    ordered=tuple((ordinal,p) for ordinal,p in enumerate(pages) if
                  all(p.core_rect[0]<=u<=p.core_rect[0]+p.core_rect[2] and
                      p.core_rect[1]<=v<=p.core_rect[1]+p.core_rect[3] for u,v in scan))
    need(len(ordered)==1,"unsupported_atlas_cross_page_or_boundary_mesh")
    ordinal,page=ordered[0]
    page_key=(*key,ordinal)
    need(isinstance(archive_geometry,(tuple,list)) and len(archive_geometry)<=8192 and
         all(isinstance(r,(tuple,list)) and len(r)==5 and
             all(isinstance(r[i],(tuple,list)) and len(r[i])==4 and
                 all(type(v) is int for v in r[i]) for i in (0,1,2,4)) and
             type(r[3]) is int for r in archive_geometry), "unverified_atlas_archive_geometry")
    matches=[r for r in archive_geometry if tuple(r[0])==page_key]
    need(len(matches)==1 and (tuple(matches[0][1]),tuple(matches[0][2]),matches[0][3],tuple(matches[0][4]))==
        (page.source_rect,page.core_rect,page.sampling_halo,page.clipped_halo_lrtb),
        "unverified_atlas_archive_geometry")
    x,y,pw,ph=page.source_rect
    uv=[]
    for u,v in scan:
        pu,pv=(u-x)/pw,(v-y)/ph
        uv.append((_unit_binary32(pu),_unit_binary32(pv if sampling.page_v_top else 1-pv)))
    xyz=tuple(tuple(mesh_word(x) for x in pos) for pos in mesh["positions"])
    return SinglePageSpriteMesh(page_key,xyz,tuple(uv),indices)
