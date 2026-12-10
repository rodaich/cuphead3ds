"""Private exact asset routes from the original Veggies player prefab to render textures.

The returned records are builder inputs, not renderable GPU assets. In
particular a resolved texture and raw Unity packing flags do not establish UVs.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

try:
    from . import cuphead_prefab_sprite_links as links
    from .cuphead_stage_atlas import BundleAtlases
    from .cuphead_stage_graph import LocalExternalResolver
    from .cuphead_stage_index import data_directory
    from .cuphead_stage_sprites import material_textures, sprite_texture
except ImportError:
    import cuphead_prefab_sprite_links as links
    from cuphead_stage_atlas import BundleAtlases
    from cuphead_stage_graph import LocalExternalResolver
    from cuphead_stage_index import data_directory
    from cuphead_stage_sprites import material_textures, sprite_texture


def texture_routes(resolver, plan, bundle_root=None, atlas_factory=BundleAtlases):
    source_rows = links.renderers(plan,resolver)

    def read(identity):
        return links.read(identity,resolver)[1]

    def follow(identity,pointer,expected):
        links.need(len(expected)==1,"prefab_texture_ambiguous_expected_class")
        path = links.namespace(resolver,identity[0])
        links.need(resolver.cache[path].get(identity[1])==identity[2],"prefab_texture_wrong_scope")
        result = links.follow(path,pointer,next(iter(expected)),resolver)
        if result.status == "explicit_null":
            return None
        links.need(result.target is not None,"prefab_texture_unresolved_reference")
        return result.target

    atlas_tags = set()
    for row in source_rows:
        if row.sprite.target is not None:
            try:
                tree = read(row.sprite.target)
                if follow(row.sprite.target,tree["m_SpriteAtlas"],{"SpriteAtlas"}) is None:
                    tags = tree.get("m_AtlasTags", ())
                    if isinstance(tags,(list,tuple)) and all(isinstance(t,str) and t for t in tags):
                        atlas_tags.update(tags)
            except Exception:
                pass  # Precise status comes from each actual route below.
    atlas = None
    if atlas_tags and bundle_root is not None:
        try:
            atlas = atlas_factory(bundle_root,atlas_tags)
        except Exception:
            pass  # Never drop back to a local image when the original links an atlas.

    out = []
    sprite_cache, material_cache = {}, {}
    for row in source_rows:
        target = row.sprite.target
        if target is not None and target not in sprite_cache:
            try:
                route = sprite_texture(target,read,follow,atlas)
            except Exception:
                route = None
            sprite_cache[target] = route
        if target is None:
            status = "authored_null" if row.sprite.status == "explicit_null" else "unverified_source"
        else:
            status = "resolved" if sprite_cache[target] is not None else "unverified_texture"
        mats = []
        for edge in row.materials:
            key = edge.target
            if key is None:
                mats.append(("authored_null" if edge.status == "explicit_null" else "unverified_source",None))
                continue
            if key not in material_cache:
                try:
                    route = material_textures(key,read,follow)
                    links.need(route["shader"] is not None,"prefab_texture_missing_material_shader")
                except Exception:
                    route = None
                material_cache[key] = route
            route = material_cache[key]
            mats.append(("resolved" if route is not None else "unverified_shader_or_texture",route))
        out.append((status,sprite_cache.get(target),row.material_vector_verified,tuple(mats)))
    return tuple(out)


def summary(rows):
    sprites = Counter(status for status,_,__,___ in rows)
    materials = Counter(status for _,__,___,mats in rows for status,_ in mats)
    textures = {route["texture"] for _,route,__,___ in rows if route is not None}
    alpha = {route["alpha_texture"] for _,route,__,___ in rows
             if route is not None and route.get("alpha_texture") is not None}
    return {"status":"original_player_texture_route_inventory","renderer_rows":len(rows),
            "sprite_route_counts":dict(sorted(sprites.items())),
            "material_route_counts":dict(sorted(materials.items())),
            "material_vectors_verified":sum(vector for _,__,vector,___ in rows),
            "distinct_sprite_textures":len(textures),"distinct_sprite_alpha_textures":len(alpha),
            "native_uv_rows":0,"covers_runtime_rendering":False}


def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("installation",type=Path)
    ap.add_argument("private_prefab_plan",type=Path)
    ap.add_argument("--bundle-root",type=Path)
    args=ap.parse_args(argv)
    try:
        import UnityPy
        private=json.loads(args.private_prefab_plan.read_text(encoding="utf-8"))
        links.need(type(private.get("schema")) is int and private["schema"]==1,
                   "prefab_texture_bad_schema")
        resolver=LocalExternalResolver(data_directory(args.installation),UnityPy.load)
        result=summary(texture_routes(resolver,private["plan"],args.bundle_root))
    except Exception:
        print('{"status":"original_player_texture_route_inventory_unverified"}')
        return 1
    print(json.dumps(result,sort_keys=True))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
