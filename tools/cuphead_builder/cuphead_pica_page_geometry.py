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
