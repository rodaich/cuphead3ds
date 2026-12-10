"""Read original player packed atlas rectangle and raw Unity transform metadata.

This does not derive per-vertex Sprite.uv from packing flags, UV0, rectangle
normalization, or renderer geometry. A linked runtime/native proof of that
mapping is deliberately a separate milestone.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass, field
import json
import math
from pathlib import Path
import struct

try:
    from . import cuphead_prefab_sprite_links as links
    from .cuphead_prefab_texture_routes import texture_routes
    from .cuphead_stage_atlas import render_key
    from .cuphead_stage_graph import LocalExternalResolver
    from .cuphead_stage_index import data_directory
except ImportError:
    import cuphead_prefab_sprite_links as links
    from cuphead_prefab_texture_routes import texture_routes
    from cuphead_stage_atlas import render_key
    from cuphead_stage_graph import LocalExternalResolver
    from cuphead_stage_index import data_directory


@dataclass(frozen=True)
class PackedAtlasReceipt:
    atlas: tuple = field(repr=False)
    render_key: tuple = field(repr=False)
    texture: tuple = field(repr=False)
    alpha_texture: tuple | None = field(repr=False)
    dimensions: tuple = field(repr=False)
    packed_rect_bits: tuple = field(repr=False)
    packed_rect_offset_bits: tuple = field(repr=False)
    atlas_rect_offset_bits: tuple = field(repr=False)
    downscale_bits: int = field(repr=False)
    packing_settings: int = field(repr=False)
    uv_transform_bits: tuple = field(repr=False)


def bits32(v):
    links.need(type(v) in (int,float) and math.isfinite(v),"invalid_packed_atlas_word")
    data=struct.pack("<f",v)
    links.need(struct.unpack("<f",data)[0]==v,"atlas_word_not_exact_binary32")
    return struct.unpack("<I",data)[0]


def words(value, keys):
    links.need(isinstance(value,dict) and set(value)==set(keys),"invalid_packed_atlas_vector")
    return tuple(bits32(value[k]) for k in keys)


def typed_identity(row, kind):
    links.need(isinstance(row,tuple) and len(row) in (3,4),"invalid_packed_atlas_identity")
    if len(row)==4:
        links.need(isinstance(row[0],str) and row[0],"invalid_packed_atlas_bundle")
    links.identity(row[-3:],kind)
    return row


def receipt(route, read):
    """Consume only a route already verified by strict source atlas key selection."""
    sprite=typed_identity(route["sprite"],"Sprite")
    links.need(len(sprite)==3,"unverified_player_sprite_namespace")
    atlas=typed_identity(route["atlas"],"SpriteAtlas")
    tex=typed_identity(route["texture"],"Texture2D")
    alpha=route["alpha_texture"]
    if alpha is not None:
        typed_identity(alpha,"Texture2D")
    original=read(sprite)
    key=render_key(original["m_RenderDataKey"])
    if len(atlas)==4:
        # Dynamic route already proved the exact CAB-local typed PPtr for both
        # textures and extracted the dimensions from the selected Texture2D.
        links.need(tex[:2]==atlas[:2] and (alpha is None or alpha[:2]==atlas[:2]),
                   "wrong_packed_atlas_texture_namespace")
        dimensions=route["texture_dimensions"]
        width,height=dimensions["width"],dimensions["height"]
    else:
        fields=read(tex)
        width,height=fields["m_Width"],fields["m_Height"]
    links.need(type(width) is int and type(height) is int and 0 < width < 2**31 and 0 < height < 2**31,
               "invalid_packed_atlas_texture_dimensions")
    rect=route["texture_rect"]
    rb=words(rect,("x","y","width","height"))
    x,y,w,h=(rect[k] for k in ("x","y","width","height"))
    links.need(x>=0 and y>=0 and w>0 and h>0 and x+w<=width and y+h<=height,
               "packed_atlas_rectangle_outside_texture")
    settings=route["settings_raw"]
    links.need(type(settings) is int and 0 <= settings < 2**32,"invalid_packed_atlas_flags")
    scale=route["atlas_downscale_multiplier"]
    scale_bits=bits32(scale)
    links.need(scale>0,"invalid_packed_atlas_downscale")
    return PackedAtlasReceipt(
        atlas,key,tex,alpha,(width,height),rb,words(route["textureRectOffset"],"xy"),
        words(route["atlasRectOffset"],"xy"),scale_bits,settings,words(route["uvTransform"],"xyzw"))


def inventory(resolver, plan, bundle_root=None):
    def read(identity):
        return links.read(identity,resolver)[1]
    counts=Counter()
    proven={}
    for status,route,_,__ in texture_routes(resolver,plan,bundle_root):
        if status=="authored_null":
            counts["authored_null"]+=1
        elif route is None:
            counts["unverified_original_texture_route"]+=1
        elif route["atlas"] is None:
            counts["no_atlas_original_route"]+=1
        else:
            try:
                row=receipt(route,read)
            except (KeyError,ValueError,TypeError,OverflowError,struct.error):
                counts["unverified_original_packed_metadata"]+=1
                continue
            counts["verified_original_packed_metadata"]+=1
            proven[route["sprite"]]=row
    return {"status":"original_player_packed_atlas_inventory",
            "renderer_rows":sum(counts.values()),"packed_atlas_rows":dict(sorted(counts.items())),
            "distinct_verified_atlas_sprites":len(proven),
            "distinct_verified_atlas_textures":len({row.texture for row in proven.values()}),
            "verified_native_sprite_uv_rows":0,"covers_rendering":False}


def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("installation",type=Path)
    ap.add_argument("private_prefab_plan",type=Path)
    ap.add_argument("--bundle-root",type=Path)
    args=ap.parse_args(argv)
    try:
        import UnityPy
        private=json.loads(args.private_prefab_plan.read_text(encoding="utf-8"))
        links.need(type(private.get("schema")) is int and private["schema"]==1,"invalid_packed_atlas_plan")
        resolver=LocalExternalResolver(data_directory(args.installation),UnityPy.load)
        result=inventory(resolver,private["plan"],args.bundle_root)
    except Exception:
        print('{"status":"original_player_packed_atlas_inventory_unverified"}')
        return 1
    print(json.dumps(result,sort_keys=True))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
