"""Materialize the original SceneLoader prefab with verified local fields."""

from . import cuphead_boot_prefab_abi as abi
from .cuphead_boot_prefab_spatial import bind_spatial, canvas_authored, canvas_view_authored
from .cuphead_boot_prefab_behaviours import bind as bind_behaviours, source_enabled
from .cuphead_boot_prefab_ui_state import bind as bind_ui, capture as capture_ui
from .cuphead_collision_layout import blob, type_name
from .cuphead_dialoguer_resource import Resources
from .cuphead_original_boot_scene import file_sha
from .cuphead_player_template_native import run_private_arm11
from .cuphead_playerinput_layout import coded_index, playerinput_layout_from_metadata
from .cuphead_scene_loader_instance_arm import GAME, OWNER, prove as prove_instance
from .cuphead_stage_index import data_directory
from .cuphead_stage_managed_storage import RawStorage
from .cuphead_startup_prefab_source import graph, lookup_boot_resource, one_ref, prefab_node, resolve

U32=0xffffffff


def need(ok):
    if not ok:
        raise ValueError("original_scene_loader_prefab_structure_unverified")


# Engine wrappers have fixed native tags; UI Image tags are allocated by the
# linked UI metadata proof, never taken from Assembly-CSharp's token namespace.
FIELDS=(
    ("canvas","Canvas","UnityEngine.Canvas","UnityEngine.UIModule",0x02ffffe9,None),
    ("fader","MonoBehaviour","UnityEngine.UI.Image","UnityEngine.UI",None,("UnityEngine.UI","Image")),
    ("icon","MonoBehaviour","UnityEngine.UI.Image","UnityEngine.UI",None,("UnityEngine.UI","Image")),
    ("camera","MonoBehaviour","SceneLoaderCamera",None,None,("","SceneLoaderCamera")),
)


def reference_plan(resources,owners,report,raw,canonical,root_slot):
    components=[c for o in owners for c in o["components"]]
    source=tuple(components[root_slot]["scope"])
    node=prefab_node(resources.resolver,source)
    need(node["status"]=="script_generated")
    indices={tuple(c["scope"]):i for i,c in enumerate(components)}
    need(len(indices)==len(components))
    parts=report["components"]
    layout=raw.build((GAME,"","SceneLoader"),canonical)
    _,tag,size=parts[root_slot]
    proof=layout["authoritative_component"]
    need(tag==OWNER==proof["typedef_token"] and size==proof["instance_payload_bytes"])
    ui=report["linked_ui"]
    ui_slots=dict(ui["component_slots"])
    ui_tags={r["typedef_token"]:r["native_tag"] for r in ui["runtime_storage_tags"]}
    slots,fixups,targets=[],[],set()
    for name,kind,typename,module,fixed_tag,script in FIELDS:
        fields=[(tok,f) for tok,f in layout["fields"].items() if f["symbol"]=="SceneLoader::"+name]
        need(len(fields)==1)
        tok,f=fields[0]
        row=raw.md.game.net.mdtables.Field.rows[(int(tok,16)&0xffffff)-1]
        sig=blob(row.Signature)
        need(str(row.Name)==name and sig[:2]==b"\x06\x12" and not row.Flags.fdStatic
             and not row.Flags.fdNotSerialized and f["signature_hex"]==sig.hex())
        coded,end=coded_index(sig,2)
        declared,foreign,type_tok=raw.row(coded)
        member=layout["reference_slot_shapes"].get(tok,{})
        need(end==len(sig) and type_name(declared)==typename and member.get("width")==4
             and member.get("raw_type_token")==type_tok)
        if module is None:
            need(not foreign)
        else:
            need(foreign)
            _,linked,scope=raw.md.resolve_ref(raw.md.game.net.mdtables,declared)
            need(scope==module and type_name(linked)==typename)
        pointer,_=resolve(source,one_ref(node,"/"+name),{kind})
        idx=indices.get(pointer)
        need(idx is not None and idx!=root_slot and idx not in targets)
        targets.add(idx)
        _,actual,width=parts[idx]
        need(components[idx]["kind"]==kind)
        if fixed_tag is not None:
            need(actual==fixed_tag)
        else:
            origin,ns,cls=components[idx].get("script") or ("","","")
            need((ns,cls)==script and origin in ((module,module+".dll") if module else (GAME,GAME[:-4])))
            if module:
                need(idx in ui_slots)
                evidence=ui["layouts"][ui_slots[idx]]["authoritative_component"]
                need((evidence["namespace"],evidence["class"])==script and
                     evidence["instance_payload_bytes"]==width and ui_tags[evidence["typedef_token"]]==actual)
            else:
                need(int(type_tok,16)==actual)
        offset=f["offset"]
        need(type(offset) is int and 0<=offset<=size-4 and offset%4==0)
        fixups.append((len(owners)+root_slot,len(slots),len(owners)+idx))
        slots.append((tag,size,offset,actual))
    need(len({s[2] for s in slots})==len(FIELDS))
    return tuple(slots),tuple(fixups)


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
    resources.resolver.private_scalars={}
    resources.resolver.private_rgba={}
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
    need(len(loader)==1)
    slots,fixups=reference_plan(resources,owners,report,RawStorage(md,sha),canonical,loader[0])
    prefab["strict_ui_scalars"]=capture_ui(owners,resources.resolver.private_scalars,
                                           resources.resolver.private_rgba)
    ui=bind_ui(prefab,report)
    need(ui.captured_component_count==3)
    need(len(ui.writes)>0 and all(file_sha(data/name)==digest for name,digest in indexed.items()))
    prefab["authored_behaviour_enabled"]=source_enabled(owners,resources,data)
    _,enabled=bind_behaviours(prefab,report)
    return (spatial["rows"],report["owner_size"],parts,canvas,views,loader[0],
            slots,fixups,ui.slots,ui.writes,enabled)


def emit(plan):
    spatial,owner_size,components,canvas,views,root_slot,slots,fixups,scalar_slots,scalar_writes,enabled=plan
    need(1<=len(spatial)<=128 and len(spatial)<=len(components)<=1024
         and 0<=root_slot<len(components) and components[root_slot][:2]==(0,OWNER))
    need(len(enabled)<=256 and all(0<=slot<len(components) and components[slot][1]==tag
         and 0x02000000<tag<0x02f00000 and type(value) is int and value in (0,1)
         for slot,tag,value in enabled) and len({row[0] for row in enabled})==len(enabled))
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
#include "cuphead_unity_objects.h"
#define LOADER_OWNER_COUNT {len(owners)}u
#define LOADER_COMP_COUNT {len(components)}u
#define LOADER_ROOT_SCRIPT {root_slot}u
#define LOADER_LINK_COUNT {len(fixups)}u
#define LOADER_SCALAR_COUNT {len(scalar_writes)}u
#define LOADER_BEHAVIOUR_COUNT {len(enabled)}u
static const CupPrefabOwnerSpec loader_owners[]={words(owners)};
static const CupPrefabComponentSpec loader_components[]={words(components)};
#if LOADER_BEHAVIOUR_COUNT
static const uint32_t loader_enabled[][3]={words(enabled or [(0,)*3])};
#endif
static const CupPrefabReferenceSlot loader_ref_slots[]={words(slots or [(0,)*4])};
static const CupPrefabReferenceFixup loader_ref_writes[]={words(fixups or [(0,)*3])};
static const CupPrefabScalarSlot loader_scalar_slots[]={words(scalar_slots or [(0,)*4])};
static const CupPrefabScalarWrite loader_scalar_writes[]={words(scalar_writes or [(0,)*3])};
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
      loader_components,LOADER_COMP_COUNT,1u,
      loader_ref_slots,{len(slots)}u,loader_ref_writes,LOADER_LINK_COUNT,
      loader_scalar_slots,{len(scalar_slots)}u,loader_scalar_writes,LOADER_SCALAR_COUNT,
      names,loader_canvas,{len(views)}u,loader_bound_rects,&loader_catalog,owners,components);
}}

/* Separate from construction: the loader must restore authored flags before
 * any lifecycle and only on the actual original clone's registered vectors. */
int cup_original_scene_loader_restore_behaviours(uint32_t generation,
    unsigned char *const *owners,uint32_t owner_count,
    unsigned char *const *components,uint32_t component_count)
{{
#if LOADER_BEHAVIOUR_COUNT
    if (owner_count!=LOADER_OWNER_COUNT || component_count!=LOADER_COMP_COUNT ||
        !cup_u_match_registered_forest(generation,owners,owner_count,components,component_count))
        return 0;
    for (uint32_t i=0;i<component_count;++i) {{
        unsigned char *owner=0;
        const CupPrefabComponentSpec *part=&loader_components[i];
        if (!cup_rt_matches_payload(components[i],part->exact_native_tag,part->payload_bytes) ||
            !cup_u_read_component_gameobject(components[i],&owner) || owner!=owners[part->owner_index])
            return 0;
    }}
    CupAuthoredBehaviour rows[LOADER_BEHAVIOUR_COUNT];
    for (uint32_t i=0;i<LOADER_BEHAVIOUR_COUNT;++i) {{
        const uint32_t *r=loader_enabled[i];
        rows[i]=(CupAuthoredBehaviour){{components[r[0]],r[1],r[2]}};
    }}
    return cup_u_restore_authored_behaviour_batch(generation,rows,LOADER_BEHAVIOUR_COUNT);
#else
    (void)generation; (void)owners; (void)owner_count; (void)components; (void)component_count;
    return 0;
#endif
}}
'''


def verify_arm11(source,compiler):
    run_private_arm11(source+r"""
#include "cuphead_unity_create.h"
static _Alignas(8) unsigned char prefab_arena[32768];
static unsigned char *owners[LOADER_OWNER_COUNT],*components[LOADER_COMP_COUNT];
static uint32_t read_le(const unsigned char *p,uint32_t n) {
    uint32_t out=0;
    for (uint32_t i=0;i<n;++i) out|=(uint32_t)p[i]<<(8u*i);
    return out;
}
static int verify_fields(void) {
#if LOADER_LINK_COUNT
    for (uint32_t i=0;i<LOADER_LINK_COUNT;++i) {
        const CupPrefabReferenceFixup *w=&loader_ref_writes[i];
        const CupPrefabReferenceSlot *s=&loader_ref_slots[w->slot_index];
        if (read_le(components[w->source_index-LOADER_OWNER_COUNT]+s->offset,4u)!=
            (uintptr_t)components[w->target_index-LOADER_OWNER_COUNT]) return 0;
    }
#endif
#if LOADER_SCALAR_COUNT
    for (uint32_t i=0;i<LOADER_SCALAR_COUNT;++i) {
        const CupPrefabScalarWrite *w=&loader_scalar_writes[i];
        const CupPrefabScalarSlot *s=&loader_scalar_slots[w->slot_index];
        if (read_le(components[w->source_index-LOADER_OWNER_COUNT]+s->offset,
                    s->kind==CUP_PREFAB_BOOL ? 1u : 4u)!=w->bits) return 0;
    }
#endif
    return 1;
}
int main(void) {
    (void)read_le;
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
    if (!verify_fields()) return 9;
#if LOADER_BEHAVIOUR_COUNT
    if (cup_original_scene_loader_restore_behaviours(g,owners,LOADER_OWNER_COUNT,
            components,LOADER_COMP_COUNT-1) ||
        !cup_original_scene_loader_restore_behaviours(g,owners,LOADER_OWNER_COUNT,
            components,LOADER_COMP_COUNT) ||
        cup_original_scene_loader_restore_behaviours(g,owners,LOADER_OWNER_COUNT,
            components,LOADER_COMP_COUNT)) return 11;
    for (uint32_t i=0;i<LOADER_BEHAVIOUR_COUNT;++i) {
        uint32_t authored=9,current=9;
        unsigned char *obj=components[loader_enabled[i][0]];
        if (!cup_u_read_authored_behaviour_enabled(obj,&authored) ||
            !cup_u_read_current_behaviour_enabled(obj,&current) ||
            authored!=loader_enabled[i][2] || current!=authored) return 12;
    }
#endif
    unsigned char *first=components[LOADER_ROOT_SCRIPT];
    if (!cup_original_scene_loader_materialize_structure(g,owners,LOADER_OWNER_COUNT,
        components,LOADER_COMP_COUNT) || components[LOADER_ROOT_SCRIPT]==first || !verify_fields()) return 10;
    return 0;
}
""",compiler,extra_sources=("cuphead_prefab_materialize.c","cuphead_prefab_reference_boot.c",
                            "cuphead_managed_string.c","cuphead_unity_scene_view_state.c"))
