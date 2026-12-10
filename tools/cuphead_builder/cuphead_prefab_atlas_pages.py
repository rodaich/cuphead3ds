"""Private PICA page packing of exact original player atlas base levels.

Authenticates all requested textures through original sprite-atlas receipts.
The reports count checked pages only. The compiler must still bind authentic
UVs, sampler state and draw triangles; none are guessed here.
"""
import argparse
from collections import Counter
import json
from pathlib import Path

try:
    from . import cuphead_prefab_sprite_links as links
    from .cuphead_prefab_atlas_receipt import receipt
    from .cuphead_prefab_pica_textures import (pages, PayloadError, BundleTextureSource,
                                               prepare_atlas_pages, texture_routes)
    from .cuphead_stage_graph import LocalExternalResolver
    from .cuphead_stage_index import data_directory
except ImportError:
    import cuphead_prefab_sprite_links as links
    from cuphead_prefab_atlas_receipt import receipt
    from cuphead_prefab_pica_textures import (pages, PayloadError, BundleTextureSource,
                                              prepare_atlas_pages, texture_routes)
    from cuphead_stage_graph import LocalExternalResolver
    from cuphead_stage_index import data_directory


def inspect(resolver,plan,bundle_root=None):
    bundle_source=None
    def factory(root,tags):
        nonlocal bundle_source
        bundle_source=BundleTextureSource(root,tags)
        return bundle_source

    routes=texture_routes(resolver,plan,bundle_root,atlas_factory=factory)
    counts=Counter()
    textures={}
    for status,route,_,__ in routes:
        if route is None or route.get("atlas") is None:
            continue
        try:
            authored=receipt(route,lambda ident:links.read(ident,resolver)[1])
        except Exception:
            counts["unverified_atlas_source_rows"]+=1
            continue
        counts["verified_atlas_source_rows"]+=1
        textures.setdefault(authored.texture,set()).add(authored.dimensions)
        if authored.alpha_texture is not None:
            counts["separate_alpha_atlas_rows_unbound"]+=1

    results=Counter()
    formats=Counter()
    total_pages,base_level_bytes,covered_pixels=0,0,0
    for identity,dimensions in textures.items():
        if len(dimensions)!=1:
            results["unverified_atlas_authored_size"]+=1
            continue
        try:
            origin,items=prepare_atlas_pages(identity,next(iter(dimensions)),resolver,bundle_source,
                                             observe_format=lambda fmt: formats.update((fmt,)))
            n,byte_count,pixels=0,0,0
            for page,native in items:
                n+=1
                byte_count+=len(native.payload)
                pixels+=page.core_rect[2]*page.core_rect[3]
            w,h=next(iter(dimensions))
            if not n or pixels!=w*h:
                raise pages.AtlasPageError("unverified_atlas_page_coverage")
        except (PayloadError,pages.AtlasPageError) as exc:
            results[str(exc)]+=1
            continue
        except Exception:
            results["unverified_atlas_page_payload"]+=1
            continue
        results["packed_"+origin]+=1
        total_pages+=n
        base_level_bytes+=byte_count
        covered_pixels+=pixels

    return {"status":"original_player_pica_atlas_page_inventory",
            "renderer_rows":len(routes),"distinct_color_textures":len(textures),
            **dict(counts),"payload_result_counts":dict(sorted(results.items())),
            "source_texture_format_counts":dict(sorted(formats.items())),
            "packed_base_level_pages":total_pages,
            "packed_base_level_bytes":base_level_bytes,"covered_source_pixels":covered_pixels,
            "covers_native_uv":False,"covers_sampler_state":False,"covers_runtime_rendering":False}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("installation",type=Path)
    p.add_argument("private_plan",type=Path)
    p.add_argument("--bundle-root",type=Path)
    args=p.parse_args(argv)
    try:
        import UnityPy
        with args.private_plan.open(encoding="utf-8") as f:
            doc=json.load(f)
        if type(doc.get("schema")) is not int or doc["schema"]!=1:
            raise ValueError()
        resolver=LocalExternalResolver(data_directory(args.installation),UnityPy.load)
        result=inspect(resolver,doc["plan"],args.bundle_root)
    except Exception:
        print('{"status":"original_player_pica_atlas_page_inventory_unverified"}')
        return 1
    print(json.dumps(result,sort_keys=True))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
