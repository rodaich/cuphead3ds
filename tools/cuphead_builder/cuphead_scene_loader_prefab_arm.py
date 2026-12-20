"""Materialize the authentic SceneLoader prefab's structural subset, not Awake."""

from . import cuphead_boot_prefab_abi as abi
from .cuphead_boot_prefab_spatial import bind_spatial, canvas_authored, canvas_view_authored
from .cuphead_dialoguer_resource import Resources
from .cuphead_original_boot_scene import file_sha
from .cuphead_player_template_native import run_private_arm11
from .cuphead_playerinput_layout import playerinput_layout_from_metadata
from .cuphead_scene_loader_instance_arm import GAME, OWNER, prove as prove_instance
from .cuphead_stage_index import data_directory
from .cuphead_startup_prefab_source import graph, lookup_boot_resource

U32=0xffffffff


def need(ok):
    if not ok:
        raise ValueError("original_scene_loader_prefab_structure_unverified")


def plan(installation,md,audit,sha):
    import UnityPy
    key=prove_instance(md,audit,sha)
    data=data_directory(installation)
    for name in ("resources.assets","globalgamemanagers","globalgamemanagers.assets"):
        need((data/name).is_file() and not (data/name).is_symlink())
    indexed={name:file_sha(data/name) for name in
             ("resources.assets","globalgamemanagers","globalgamemanagers.assets")}
    resources=Resources(data,UnityPy.load)
    source,pointer=lookup_boot_resource(resources.manager_trees(),key)
    root=resources.follow(source,pointer,"GameObject")
    owners=graph(resources,root,root_script="SceneLoader")
    spatial=bind_spatial(resources,data,owners)
    canvas=canvas_authored(resources,owners)
    views=canvas_view_authored(resources,owners)
    prefab={"original_assembly_sha256":sha,"owners":owners,"canvas_view":views}
    canonical=(playerinput_layout_from_metadata(md,sha),)
    report=abi.prove(prefab,md,sha,canonical)
    parts=report["components"]
    need(len(spatial["rows"])==len(owners) and all(row is not None for row in parts))
    loader=[i for i,(o,t,s) in enumerate(parts) if o==0 and t==OWNER]
    need(len(loader)==1 and all(file_sha(data/name)==digest for name,digest in indexed.items()))
    return spatial["rows"],report["owner_size"],parts,canvas,views,loader[0]


def emit(plan):
    spatial,owner_size,components,canvas,views,root_slot=plan
    need(1<=len(spatial)<=128 and len(spatial)<=len(components)<=1024
         and 0<=root_slot<len(components) and components[root_slot][:2]==(0,OWNER))
    def words(v):
        if isinstance(v,(list,tuple)):
            return "{"+",".join(map(words,v))+"}"
        need(type(v) is int and 0<=v<=U32)
        return f"0x{v:08x}u"

    owners,names,indices,rects=[],[],[],[]
    for i,row in enumerate(spatial):
        name=row["name"].encode("utf-16-le","strict")
        units=[int.from_bytes(name[j:j+2],"little") for j in range(0,len(name),2)]
        indices.append((len(names),len(units)))
        names.extend(units)
        parent=U32 if row["parent"] is None else row["parent"]
        need((i==0 and parent==U32 or i>0 and 0<=parent<i)
             and type(row["rect"]) is bool)
        owners.append((owner_size,parent,row["active"],int(row["rect"])+1,row["layer"],row["pose"]))
        if row["rect"]:
            need(tuple(map(len,row["rect_words"]))==(2,)*5)
            rects.append(row["rect_words"])
        else:
            rects.append(((0,0),)*5)
    rect_initializer=",".join(f"&loader_rects[{i}]" if r["rect"] else "0" for i,r in enumerate(spatial))
    rect_decl=f"static const CupRectAuthoredWords loader_rects[]={words(rects)};" if any(r["rect"] for r in spatial) else ""
    return f'''
#include "cuphead_prefab_materialize.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#define LOADER_OWNER_COUNT {len(owners)}u
#define LOADER_COMP_COUNT {len(components)}u
#define LOADER_ROOT_SCRIPT {root_slot}u
static const CupPrefabOwnerSpec loader_owners[]={words(owners)};
static const CupPrefabComponentSpec loader_components[]={words(components)};
static const uint16_t loader_names[]={words(names or [0])};
static const uint32_t loader_name_slices[][2]={words(indices)};
{rect_decl}
static const CupRectAuthoredWords *const loader_bound_rects[]={{ {rect_initializer} }};
static const CupBootCanvasViewRow loader_canvas[]={words(views or [(0,)*14])};
static const CupBootCanvasGroupRow loader_groups[]={words(canvas["groups"] or [(0,(0,)*5)])};
static const uint32_t loader_renderers[]={words(canvas["renderers"] or [0])};
static const CupBootCanvasCatalog loader_catalog={{
    loader_groups,{len(canvas["groups"])}u,loader_renderers,{len(canvas["renderers"])}u
}};

int cup_original_scene_loader_materialize_structure(uint32_t generation,
    unsigned char **owners,uint32_t owner_count,unsigned char **components,uint32_t component_count)
{{
    if (!generation || generation!=cup_rt_generation() || !owners || !components ||
        owner_count!=LOADER_OWNER_COUNT || component_count!=LOADER_COMP_COUNT) return 0;
    const unsigned char *names[LOADER_OWNER_COUNT];
    for (uint32_t i=0;i<LOADER_OWNER_COUNT;++i) {{
        names[i]=cup_rt_intern_string(loader_names+loader_name_slices[i][0],loader_name_slices[i][1]);
        if (!names[i]) return 0;
    }}
    return cup_u_materialize_original_boot_structure(generation,loader_owners,LOADER_OWNER_COUNT,
      loader_components,LOADER_COMP_COUNT,1u,0,0,0,0,0,0,0,0,
      names,loader_canvas,{len(views)}u,loader_bound_rects,&loader_catalog,owners,components);
}}
'''


def verify_arm11(source,compiler):
    run_private_arm11(source+r"""
#include "cuphead_unity_create.h"
static _Alignas(8) unsigned char prefab_arena[32768];
static unsigned char *owners[LOADER_OWNER_COUNT],*components[LOADER_COMP_COUNT];
int main(void) {
    if (!cup_rt_bind_arena(prefab_arena,sizeof prefab_arena)) return 1;
    const uint32_t g=cup_rt_generation();
    if (cup_original_scene_loader_materialize_structure(g,owners,LOADER_OWNER_COUNT,
            components,LOADER_COMP_COUNT-1) || owners[0] || components[0]) return 2;
    if (!cup_original_scene_loader_materialize_structure(g,owners,LOADER_OWNER_COUNT,
            components,LOADER_COMP_COUNT)) return 3;
    for (uint32_t i=0;i<LOADER_OWNER_COUNT;++i) {
        const unsigned char *actual=0;
        if (!cup_u_read_named_gameobject(owners[i],&actual) ||
            actual!=cup_rt_intern_string(loader_names+loader_name_slices[i][0],
                                         loader_name_slices[i][1])) return 4;
    }
    for (uint32_t i=0;i<LOADER_COMP_COUNT;++i) {
        unsigned char *owner=0;
        if (!cup_rt_matches_payload(components[i],loader_components[i].exact_native_tag,
                                   loader_components[i].payload_bytes)
            || !cup_u_read_component_gameobject(components[i],&owner)
            || owner!=owners[loader_components[i].owner_index]) return 5;
        if (loader_components[i].exact_native_tag==CUP_NATIVE_TRANSFORM) {
            const CupRectAuthoredWords *expected=loader_bound_rects[loader_components[i].owner_index];
            CupRectAuthoredWords actual;
            int read=cup_u_read_authored_rect(components[i],&actual);
            if (read!=(expected!=0)) return 7;
            if (expected) for (uint32_t j=0;j<5;++j) for (uint32_t k=0;k<2;++k)
                if (actual[j][k]!=(*expected)[j][k]) return 8;
        }
    }
    if (cup_u_get_unique_exact_component(owners[0],UINT32_C(0x02000afc))!=components[LOADER_ROOT_SCRIPT])
        return 6;
    return 0;
}
""",compiler,extra_sources=("cuphead_prefab_materialize.c","cuphead_prefab_reference_boot.c",
                            "cuphead_managed_string.c","cuphead_unity_scene_view_state.c"))
