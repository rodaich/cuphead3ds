"""Prepare verified original opening, title or Root Pack SpriteRenderer static rows; output stays private."""
import argparse
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass, field
import io
import json
from pathlib import Path
import hashlib

try:
    from .cuphead_prefab_sprite_links import LocalExternalResolver, SpriteLinks, follow, namespace, read, need
    from .cuphead_prefab_sprite_runtime import encode
    from .cuphead_prefab_sprite_source import appearance_words
    from .cuphead_stage_sprites import sprite_texture
    from .cuphead_stage_atlas import BundleAtlases
    from .cuphead_stage_index import data_directory
except ImportError:
    from cuphead_prefab_sprite_links import LocalExternalResolver, SpriteLinks, follow, namespace, read, need
    from cuphead_prefab_sprite_runtime import encode
    from cuphead_prefab_sprite_source import appearance_words
    from cuphead_stage_sprites import sprite_texture
    from cuphead_stage_atlas import BundleAtlases
    from cuphead_stage_index import data_directory


@dataclass(frozen=True)
class StageRenderer:
    owner: tuple = field(repr=False)
    ordinal: int
    links: SpriteLinks = field(repr=False)
    appearance: tuple = field(repr=False)
    texture_receipt: dict | None = field(repr=False)



SCENES={
    0:("level0","verified_original_boot_structure","boot"),
    1:("level1","verified_original_title_structure","title"),
    12:("level12","verified_original_root_pack_structure","root_pack"),
}


def scene_scope(plan):
    index=plan.get("build_index")
    need(type(index) is int and index in SCENES and plan.get("schema")==1,"stage_renderer_wrong_scene")
    file,status,label=SCENES[index]
    need((plan.get("serialized_file"),plan.get("status"))==(file,status),"stage_renderer_wrong_scene")
    return index,file,label

def stage_renderer_sources(plan,resolver,*,dynamic=None):
    """Read exact checked typetrees/PPtrs from each verified owner slot.

    Texture receipt preserves the original SpriteAtlas route separately. The
    linked native Sprite identity does not stand in for its live GPU texture.
    Caller publishes source identities with independent complete scene binding.
    """
    index,level,_=scene_scope(plan)
    result=[]
    exact={"resolved_local","resolved_external","explicit_null"}
    def resolved(source,pointer,kinds):
        path=namespace(resolver,source[0])
        need(resolver.cache[path].get(source[1])==source[2],
             "stage_renderer_wrong_texture_source_type")
        kinds=tuple(kinds)
        need(len(kinds)==1,"stage_renderer_ambiguous_texture_target_type")
        link=follow(path,pointer,kinds[0],resolver)
        need(link.status in exact,"stage_renderer_unverified_texture_pointer")
        return link.target
    for group in plan["roots"]:
        for entry in group["owners"]:
            owner=(level,entry["game_object"],"GameObject")
            components=entry["components"]
            if not any(c["type"]=="SpriteRenderer" for c in components):
                continue
            owner_path,owner_tree=read(owner,resolver)
            authored=owner_tree["m_Component"]
            need(len(authored)==len(components),"stage_renderer_owner_component_inventory_changed")
            for ordinal,c in enumerate(components):
                if c["type"]!="SpriteRenderer":
                    continue
                renderer=(level,c["path_id"],"SpriteRenderer")
                source,tree=read(renderer,resolver)
                need(c["source_status"]=="decoded" and
                     follow(owner_path,authored[ordinal]["component"],"SpriteRenderer",resolver).target==renderer and
                     follow(source,tree.get("m_GameObject"),"GameObject",resolver).target==owner,
                     "stage_renderer_owner_slot_unverified")
                sprite=follow(source,tree.get("m_Sprite"),"Sprite",resolver)
                raw=tree.get("m_Materials")
                need(type(raw) is list and len(raw)<=128,"stage_renderer_material_vector_unverified")
                mats=tuple(follow(source,p,"Material",resolver) for p in raw)
                need(sprite.status in exact and all(m.status in exact for m in mats),
                     "stage_renderer_authored_asset_pointer_unverified")
                texture=None if sprite.target is None else sprite_texture(sprite.target,
                     lambda key: read(key,resolver)[1],resolved,dynamic)
                result.append(StageRenderer(owner,ordinal,SpriteLinks(renderer,sprite,mats,True,True),
                                            appearance_words(tree),texture))
    # Reuse exact namespace/identity mapping and reject repeat renderers.
    if result or index!=0:
        encode(row.links for row in result)
    return tuple(result)


def load_original_stage_renderers(install,plan,*,loader=None,dynamic=None,bundle_root=None,
                                  atlas_factory=BundleAtlases):
    """Read the original private installation and require the same scene bytes as its plan."""
    _,level,_=scene_scope(plan)
    if loader is None:
        import UnityPy
        loader=UnityPy.load
    resolver=LocalExternalResolver(data_directory(install),loader)
    source=namespace(resolver,level)
    def digest():
        with source.open("rb") as f:
            return hashlib.file_digest(f,"sha256").hexdigest()
    before=digest()
    need(before==plan.get("serialized_sha256"),"stage_renderer_world_source_changed")
    need(dynamic is None or bundle_root is None,"stage_renderer_ambiguous_atlas_provider")
    if bundle_root is not None:
        tags=set()
        for root in plan["roots"]:
            for owner in root["owners"]:
                for c in owner["components"]:
                    if c["type"]!="SpriteRenderer":
                        continue
                    ns,tree=read((level,c["path_id"],"SpriteRenderer"),resolver)
                    link=follow(ns,tree.get("m_Sprite"),"Sprite",resolver)
                    need(link.status in {"resolved_local","resolved_external","explicit_null"},
                         "stage_renderer_unverified_atlas_sprite")
                    if link.target is not None:
                        data=read(link.target,resolver)[1]
                        names=data.get("m_AtlasTags",[])
                        need(isinstance(names,(list,tuple)) and all(type(n) is str and n for n in names),
                             "stage_renderer_unverified_atlas_tags")
                        tags.update(names)
        if tags:
            dynamic=atlas_factory(bundle_root,tags)
    rows=stage_renderer_sources(plan,resolver,dynamic=dynamic)
    need(before==digest(),"stage_renderer_world_source_changed")
    return rows


def bind_stage_renderer_indices(forest,rows):
    """Map original authored owner/component slots to exact allocated batch indices."""
    rows=tuple(rows)
    scene=forest.build_index
    need(type(scene) is int and scene in SCENES,"stage_renderer_wrong_scene")
    level=SCENES[scene][0]
    owners=forest.member_paths[:len(forest.owners)]
    components=forest.member_paths[len(owners):]
    need(len(components)==len(forest.components),"stage_renderer_forest_shape_unverified")
    native=0x02fffff6
    scoped={i:[] for i in range(len(owners))}
    for i,(owner,tag,_) in enumerate(forest.components):
        need(owner in scoped,"stage_renderer_forest_owner_unverified")
        scoped[owner].append((i,tag,components[i]))
    encoded,assets=((),()) if scene==0 and not rows else encode(row.links for row in rows)
    bound=[]
    for row,links in zip(rows,encoded):
        need(row.owner[0]==level and row.links.renderer[0]==level and
             row.owner[1] in owners,"stage_renderer_forest_owner_unverified")
        i=owners.index(row.owner[1])
        need(0<=row.ordinal<len(scoped[i]),"stage_renderer_forest_slot_unverified")
        j,tag,path=scoped[i][row.ordinal]
        need(tag==native and path==row.links.renderer[1],"stage_renderer_forest_slot_unverified")
        bound.append((i,j,links,row.appearance))
    need({x[1] for x in bound}=={i for i,(_,tag,_) in enumerate(forest.components) if tag==native},
         "stage_renderer_forest_inventory_incomplete")
    return tuple(bound),assets

def _render_private_sprite_catalog(forest,rows,scene):
    need(forest.build_index==scene and scene in (0,1),"stage_renderer_wrong_scene")
    label="title" if scene else "boot"
    contract="cup_title_scene_forest_contract" if scene else "cup_boot_scene_forest_contract"
    bound,_=bind_stage_renderer_indices(forest,rows)
    need((len(bound)>0 or scene==0) and len(bound)<=256,"stage_renderer_native_capacity")
    def c(value):
        if isinstance(value,tuple):
            return "{"+",".join(map(c,value))+"}"
        return f"0x{value:x}u"
    parts=['#include "cuphead_title_sprite_bindings.h"',f'#include "cuphead_{label}_scene_source.h"']
    initializers=[]
    for n,(owner,component,(renderer,sprite,materials),appearance) in enumerate(bound):
        mat=f"materials_{n}" if materials else "0"
        if materials:
            parts.append(f"static const CupRenderObjectKey {mat}[]={c(materials)};")
        initializers.append(
            f"  {{{owner}u,{component}u,{{{c(renderer)},{c(sprite)},{mat},{len(materials)}u}},{c(appearance)}}},")
    if bound:
        parts.extend(["static const CupTitleSpriteRow rows[]={",*initializers,"};"])
    pointer="rows" if bound else "0"
    parts.extend([f"const CupTitleSpriteCatalog cup_original_{label}_sprites={{"+
                  f"{len(forest.owners)}u,{len(forest.components)}u,{len(bound)}u,{pointer}"+"};",r"""
int cup_original_@SCENE@_bind_sprites(CupTitleSpriteBindings *state,const CupVerifiedSceneForestInstance *scene,
    CupBoundSpriteLinks *links,uint32_t capacity,CupResolveRenderAsset resolve,void *context)
{
    return cup_@SCENE@_sprites_bind(state,&cup_original_@SCENE@_sprites,scene,&@CONTRACT@,
                                  links,capacity,resolve,context);
}
""".replace("@SCENE@",label).replace("@CONTRACT@",contract)])
    return "\n".join(parts).encode("ascii")


def render_private_title_sprite_catalog(forest,rows):
    """Emit the title renderer bindings using the PICA route's exact namespaces."""
    return _render_private_sprite_catalog(forest,rows,1)


def render_private_boot_sprite_catalog(forest,rows):
    """Emit the authored opening renderer bindings in the exact scene-0 slots."""
    return _render_private_sprite_catalog(forest,rows,0)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("installation",type=Path)
    p.add_argument("private_world_plan",type=Path)
    p.add_argument("--bundle-root",type=Path)
    args=p.parse_args(argv)
    phase="world_plan_unverified"
    label="scene"
    try:
        with redirect_stderr(io.StringIO()),redirect_stdout(io.StringIO()):
            world=json.loads(args.private_world_plan.read_text(encoding="utf-8"))
            _,_,label=scene_scope(world)
            phase="authored_state_or_asset_route_unverified"
            rows=load_original_stage_renderers(args.installation,world,bundle_root=args.bundle_root)
    except Exception:
        print(json.dumps({"status":f"original_{label}_renderer_sources_unverified","phase":phase},sort_keys=True))
        return 1
    print(json.dumps({"status":f"verified_original_{label}_renderer_sources","renderer_count":len(rows),
           "linked_texture_count":sum(r.texture_receipt is not None for r in rows),
           "material_slots":sum(len(r.links.materials) for r in rows),
           "covers_native_scene_admission":False,"covers_draw":False},sort_keys=True))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
