"""Prepare private verified scene PICA pages and an independent catalog."""
import argparse
from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
import re
from hashlib import file_digest

from .cuphead_levels_private_data import exclusive_write
from .cuphead_pica_page_archive import c_catalog, write_original_atlas_archive
from .cuphead_pica_atlas_pages import plan as atlas_plan
from .cuphead_prefab_atlas_receipt import typed_identity
from .cuphead_prefab_sprite_runtime import encode
from .cuphead_prefab_pica_textures import BundleTextureSource
from .cuphead_stage_index import data_directory
from .cuphead_stage_sprite_sources import LocalExternalResolver, load_original_stage_renderers, need, read, scene_scope

FILES=("root-pack-pages.bin","root-pack-pages.inc","root-pack-textures.json")
ROUTE_FILE="root-pack-texture-routes.inc"
GEOMETRY_FILE="root-pack-page-geometry.inc"


def texture_inputs(rows, resolver, bundle_source, *, allow_empty=False):
    """Get dimensions independently for each exact color and alpha texture."""
    dimensions={}
    routes=[]
    def probe(identity):
        key=typed_identity(identity,"Texture2D")
        if key not in dimensions:
            if len(key)==4:
                need(bundle_source is not None,"stage_pages_need_bundle_lineage")
                tree=bundle_source.read_texture(key,lambda metadata,*_: metadata)
            else:
                tree=read(key,resolver)[1]
            wh=(tree.get("m_Width"),tree.get("m_Height"))
            need(all(type(v) is int and 0<v<=16384 for v in wh),"stage_pages_bad_dimensions")
            dimensions[key]=wh
        return key
    for row in rows:
        route=row.texture_receipt
        if route is None:
            need(row.links.sprite.status=="explicit_null","stage_pages_unverified_renderer_texture")
            routes.append((row.links.renderer,None,None))
            continue
        need(route.get("sprite")==row.links.sprite.target,"stage_pages_renderer_sprite_mismatch")
        color=probe(route["texture"])
        if "texture_dimensions" in route:
            expected=route["texture_dimensions"]
            need((expected.get("width"),expected.get("height"))==dimensions[color],
                 "stage_pages_changed_texture_dimensions")
        alpha=probe(route["alpha_texture"]) if route["alpha_texture"] is not None else None
        routes.append((row.links.renderer,color,alpha))
    namespaces=sorted({tex[:-2] for tex in dimensions})
    keys={}
    for tex in dimensions:
        scope=tex[:-2]
        pid=tex[-2]&0xffffffffffffffff
        keys[tex]=(namespaces.index(scope)+1,pid&0xffffffff,pid>>32)
    need((keys or allow_empty) and len(set(keys.values()))==len(keys),"stage_pages_empty_or_ambiguous_texture_keys")
    requests=tuple(sorted((key,tex,dimensions[tex]) for tex,key in keys.items()))
    bindings=tuple((renderer,keys.get(color),keys.get(alpha)) for renderer,color,alpha in routes)
    return requests,bindings


def c_native_routes(rows,bindings):
    """Use the exact same private renderer/sprite namespace as native stage links."""
    source=tuple(row.links for row in rows)
    exact,_=encode(source)
    need(len(source)==len(bindings),"stage_pages_native_route_inventory_mismatch")
    null=(0,0,0)
    def key(value):
        need(type(value) is tuple and len(value)==3 and
             all(type(v) is int and 0<=v<=0xffffffff for v in value),"stage_pages_bad_native_route_key")
        return "{"+",".join(str(v)+"u" for v in value)+"}"
    lines=[]
    for link,(renderer,sprite,_),(raw,color,alpha) in zip(source,exact,bindings):
        need(raw==link.renderer and ((sprite==null)==(color is None)) and
             (alpha is None or color is not None),"stage_pages_bad_native_route")
        lines.append("{"+",".join(key(x) for x in (renderer,sprite,color or null,alpha or null))+"}")
    return "{\n"+",\n".join(lines)+"\n}"


def c_native_geometry(pages,geometry,requests):
    """Emit integer scanline coordinates joined to the exact private GPU rows."""
    expected={}
    for base_key,_,dimensions in requests:
        for i,page in enumerate(atlas_plan(*dimensions)):
            key=(*base_key,i)
            need(key not in expected,"stage_pages_duplicate_geometry_key")
            expected[key]=(dimensions,page.source_rect,page.core_rect,page.sampling_halo,
                           page.clipped_halo_lrtb)
    need(len(pages)==len(geometry)==len(expected) and len(expected)>0,
         "stage_pages_geometry_inventory_mismatch")
    lines=[]
    def words(values):
        return "{"+",".join(f"{i}u" for i in values)+"}"
    matched=set()
    for packed,(key,source,core,halo,clipped) in zip(pages,geometry,strict=True):
        witness=expected.get(key)
        need(key==packed.key and key not in matched and witness is not None and
             witness[1:]==(source,core,halo,clipped) and source[2:]==(packed.width,packed.height),
             "stage_pages_geometry_lineage_mismatch")
        matched.add(key)
        lines.append("{"+",".join((words(key),words(witness[0]),words(source),words(core),
                                    f"{halo}u",words(clipped)))+"}")
    return "{\n"+",\n".join(lines)+"\n}"


def c_boot_catalog(page_count,route_count):
    """Declare scene-0 archive, matching geometry and routes as one input."""
    need(type(page_count) is int and 0<=page_count<=4096 and
         type(route_count) is int and 0<=route_count<=256 and
         (not page_count or route_count),"boot_pages_bad_catalog_counts")
    lines=['#include "cuphead_opening_page_catalog.h"']
    if page_count:
        lines.extend((
            'static const CupPicaArchiveRow pages[]=',
            '#include "boot-pages.inc"',
            ';',
            'static const CupPicaPageGeometryRow geometry[]=',
            '#include "boot-page-geometry.inc"',
            ';',
            'static const CupStageSpritePageRoute routes[]=',
            '#include "boot-texture-routes.inc"',
            ';',
            f'_Static_assert(sizeof pages/sizeof *pages=={page_count}u,"page count");',
            f'_Static_assert(sizeof geometry/sizeof *geometry=={page_count}u,"geometry count");',
            f'_Static_assert(sizeof routes/sizeof *routes=={route_count}u,"route count");',
        ))
    else:
        need(not route_count,"boot_pages_bad_catalog_counts")
    pointers="pages,geometry,routes" if page_count else "0,0,0"
    lines.append(f"const CupOpeningPageCatalog cup_original_boot_page_catalog={{0u,{page_count}u,{route_count}u,{pointers}}};")
    return "\n".join(lines).encode("ascii")+b"\n"


def c_title_catalog(page_count,route_count):
    """Bind the title SD archive, page geometry and renderer routes together."""
    need(0<page_count<=4096 and 0<route_count<=256,"title_pages_bad_catalog_counts")
    lines=['#include "cuphead_title_page_catalog.h"',
           'static const CupPicaArchiveRow pages[]=',
           '#include "title-pages.inc"', ';',
           'static const CupPicaPageGeometryRow geometry[]=',
           '#include "title-page-geometry.inc"', ';',
           'static const CupStageSpritePageRoute routes[]=',
           '#include "title-texture-routes.inc"', ';',
           f'_Static_assert(sizeof pages/sizeof *pages=={page_count}u,"page count");',
           f'_Static_assert(sizeof geometry/sizeof *geometry=={page_count}u,"geometry count");',
           f'_Static_assert(sizeof routes/sizeof *routes=={route_count}u,"route count");',
           f'const CupTitlePageCatalog cup_original_title_page_catalog={{1u,{page_count}u,{route_count}u,pages,geometry,routes}};']
    return ("\n".join(lines)+"\n").encode("ascii")



def write_bundle(directory,requests,bindings,resolver,bundle_source,check_source=None,*,native_routes=None,build_index=12,opening_mesh_emitter=None,title_mesh_emitter=None,title_scene_sha256=None):
    """Use a fresh output directory inside the user's own private workspace."""
    need(type(build_index) is int and build_index in (0,1,12),"stage_pages_invalid_scene")
    need(all(typed_identity(renderer,"SpriteRenderer")[0]==f"level{build_index}"
             for renderer,_,_ in bindings),"stage_pages_invalid_scene")
    need(requests or (build_index==0 and check_source is not None
                     and all(color is None and alpha is None for _,color,alpha in bindings)),
         "stage_pages_empty_or_ambiguous_texture_keys")
    prefix,label={0:("boot","boot"),1:("title","title"),12:("root-pack","root_pack")}[build_index]
    def named(name):
        return directory/name.replace("root-pack",prefix,1)
    need(opening_mesh_emitter is None or (build_index==0 and callable(opening_mesh_emitter)),
         "stage_pages_wrong_mesh_scope")
    need(title_mesh_emitter is None or (build_index==1 and callable(title_mesh_emitter)),
         "stage_pages_wrong_mesh_scope")
    need(title_scene_sha256 is None or (build_index==1 and type(title_scene_sha256) is str and
         re.fullmatch(r"[0-9a-f]{64}",title_scene_sha256)),"title_pages_invalid_scene_digest")
    mesh_emitter=opening_mesh_emitter if build_index==0 else title_mesh_emitter
    directory.mkdir(mode=0o700,exist_ok=False)
    archive,catalog,routes=map(named,FILES)
    native=named(ROUTE_FILE)
    shape=named(GEOMETRY_FILE)
    mesh=directory/f"{prefix}-page-meshes.c"
    boot_catalog=directory/"boot-page-catalog.c"
    title_catalog=directory/"title-page-catalog.c"
    title_receipt=directory/"title-pages-receipt.json"
    try:
        geometry=[]
        def observe(key,page):
            geometry.append((key,page.source_rect,page.core_rect,page.sampling_halo,page.clipped_halo_lrtb))
        pages=(write_original_atlas_archive(archive,requests,resolver,bundle_source,observe_page=observe)
               if requests else ())
        if requests:
            native_geometry=c_native_geometry(pages,geometry,requests)
            exclusive_write(catalog,c_catalog(pages).encode("ascii"))
            exclusive_write(shape,native_geometry.encode("ascii"))
        exclusive_write(routes,json.dumps({"schema":2,"build_index":build_index,"texture_links":bindings,
                           "coordinate_basis":"original_decoded_scanlines",
                           "geometry_fields":["page_key","source_rect","core_rect","halo","clipped_halo_lrtb"],
                           "page_geometry":geometry,
                           "texture_dimensions":[(key,size) for key,_,size in requests]},
                           separators=(",",":")).encode("ascii"))
        if native_routes is not None and pages:
            exclusive_write(native,native_routes.encode("ascii"))
        if build_index==0:
            need(not pages or (native_routes is not None and bindings),"boot_pages_missing_native_routes")
            exclusive_write(boot_catalog,c_boot_catalog(len(pages),len(bindings) if pages else 0))
        if build_index==1:
            need(native_routes is not None and bindings,"title_pages_missing_native_routes")
            exclusive_write(title_catalog,c_title_catalog(len(pages),len(bindings)))
        if mesh_emitter is not None:
            exclusive_write(mesh,mesh_emitter(geometry).encode("ascii"))
        if check_source is not None:
            check_source()
        if title_scene_sha256 is not None:
            with archive.open("rb") as f:
                digest=file_digest(f,"sha256").hexdigest()
            exclusive_write(title_receipt,json.dumps({"schema":"cuphead-title-sd-pages-v1",
                "scene_sha256":title_scene_sha256,"bytes":sum(p.length for p in pages),
                "sha256":digest},separators=(",",":")).encode("ascii"))
    except BaseException:
        for path in (archive,catalog,routes,native,shape,mesh,boot_catalog,title_catalog,title_receipt):
            path.unlink(missing_ok=True)
        directory.rmdir()
        raise
    return {"status":f"verified_original_{label}_pica_page_archive","renderer_rows":len(bindings),
            "source_textures":len(requests),"packed_pages":len(pages),
            "packed_bytes":sum(row.length for row in pages),"covers_gpu_draw":False}


def collect(installation,world,bundle_root,loader=None):
    scene_scope(world)
    if loader is None:
        import UnityPy
        loader=UnityPy.load
    bundle=None
    def factory(root,tags):
        nonlocal bundle
        bundle=BundleTextureSource(root,tags)
        return bundle
    rows=load_original_stage_renderers(installation,world,bundle_root=bundle_root,loader=loader,atlas_factory=factory)
    return rows,LocalExternalResolver(data_directory(installation),loader),bundle


def prepare_collected(installation,world,directory,rows,resolver,bundle,*,opening_mesh_observations=None,title_mesh_observations=None):
    index,level,_=scene_scope(world)
    need((opening_mesh_observations is None or index==0) and
         (title_mesh_observations is None or index==1),"stage_pages_wrong_mesh_scope")
    requests,bindings=texture_inputs(rows,resolver,bundle,allow_empty=index==0)
    def checked_scene():
        path=data_directory(installation)/level
        need(path.is_file() and not path.is_symlink(),"stage_pages_invalid_scene")
        with path.open("rb") as f:
            need(file_digest(f,"sha256").hexdigest()==world.get("serialized_sha256"),"stage_pages_scene_changed")
    emitter=None
    observations=opening_mesh_observations if index==0 else title_mesh_observations
    # Scene 0's verified authored inventory can have no SpriteRenderers.
    # Emit its required link symbol in that case. This is not a claim that
    # the live camera is a clear-only pass, nor a fallback for unobserved rows.
    if index==0 and not rows and observations is None and world.get("roots"):
        need(not any(c["type"]=="SpriteRenderer" for root in world["roots"]
                     for owner in root["owners"] for c in owner["components"]),
             "boot_pages_missing_renderer_rows")
        observations=()
    if observations is not None:
        from .cuphead_opening_page_mesh import emit_c, original_mesh_loader
        def emitter(geometry):
            return emit_c(world,rows,bindings,geometry,observations,original_mesh_loader(resolver),build_index=index)
    return write_bundle(directory,requests,bindings,resolver,bundle,checked_scene,
                        native_routes=c_native_routes(rows,bindings) if requests else None,
                        build_index=index,opening_mesh_emitter=emitter if index==0 else None,
                        title_mesh_emitter=emitter if index==1 else None,
                        title_scene_sha256=world.get("serialized_sha256") if index==1 else None)


def prepare(installation,world,directory,bundle_root,loader=None):
    return prepare_collected(installation,world,directory,*collect(installation,world,bundle_root,loader))


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("installation",type=Path)
    p.add_argument("private_world_plan",type=Path)
    p.add_argument("--private-output-dir",type=Path,required=True,
                   help="Fresh directory in a private parent (Windows inherits its ACL)")
    p.add_argument("--bundle-root",type=Path)
    args=p.parse_args(argv)
    stage="world_plan"
    label="scene"
    try:
        with redirect_stdout(io.StringIO()),redirect_stderr(io.StringIO()):
            world=json.loads(args.private_world_plan.read_text(encoding="utf-8"))
            _,_,label=scene_scope(world)
            stage="source_texture_payload"
            result=prepare(args.installation,world,args.private_output_dir,args.bundle_root)
    except Exception:
        print(json.dumps({"status":f"original_{label}_pica_page_archive_unverified","stage":stage}))
        return 1
    print(json.dumps(result,sort_keys=True))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
