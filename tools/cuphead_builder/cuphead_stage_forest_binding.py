"""Private Root Pack to native forest binding; no lifecycle or external fixups."""
from dataclasses import dataclass, field
import hashlib
import re

try:
    from .cuphead_levels_private_data import exclusive_write
    from .cuphead_prefab_binding import ENGINE_TAGS, UINT32_MAX, size_ok, register_authoritative_components, managed_layout_index
    from .cuphead_stage_world_plan import build_plan, linked, refs, need
    from .cuphead_stage_graph import stage_graph
    from .cuphead_stage_index import data_directory
except ImportError:
    from cuphead_levels_private_data import exclusive_write
    from cuphead_prefab_binding import ENGINE_TAGS, UINT32_MAX, size_ok, register_authoritative_components, managed_layout_index
    from cuphead_stage_world_plan import build_plan, linked, refs, need
    from cuphead_stage_graph import stage_graph
    from cuphead_stage_index import data_directory


@dataclass(frozen=True)
class SceneForestBatch:
    roots: int
    owners: tuple = field(repr=False)
    components: tuple = field(repr=False)
    slots: tuple = field(repr=False)
    fixups: tuple = field(repr=False)
    member_paths: tuple = field(repr=False)
    script_identities: tuple = field(repr=False)
    owner_names: tuple = field(repr=False)


def bind_forest(graph, *, mono_scripts, managed_capabilities, assembly_sha256, engine_sizes,
                reference_contracts=(), player_input_layout=None):
    """Build exact CupPrefab rows from one raw scene graph and independent ABIs.

    Reference contracts are (declaring native tag, exact PPtr field path,
    payload offset, concrete target tag); a contract applies to every
    instance of that type. Only addresses inside the admitted forest or
    canonical null may be entered in the native fixup transaction.
    """
    plan=build_plan(graph)
    nodes={n["path_id"]:n for n in graph["objects"]}
    owner_rows=[o for group in plan["roots"] for o in group["owners"]]
    owner_paths=[o["game_object"] for o in owner_rows]
    transform_indices={o["transform"]:i for i,o in enumerate(owner_rows)}
    need(type(assembly_sha256) is str and re.fullmatch(r"[0-9a-f]{64}",assembly_sha256)
         and type(mono_scripts) is dict,"stage_forest_bad_layout_provenance")
    managed=managed_layout_index((player_input_layout,),assembly_sha256) if player_input_layout is not None else {}
    register_authoritative_components(managed_capabilities,assembly_sha256,managed)
    need(type(engine_sizes) is dict and set(engine_sizes)<=set(ENGINE_TAGS)
         and all(size_ok(s) for s in engine_sizes.values()),"stage_forest_bad_engine_layouts")

    def engine(kind):
        need(kind in engine_sizes,"stage_forest_unmapped_engine_type")
        return ENGINE_TAGS[kind],engine_sizes[kind]

    owners,components,component_paths,identities=[],[],[],[]
    file=plan["serialized_file"]
    for i,row in enumerate(owner_rows):
        parent=row["parent"]
        p=UINT32_MAX if parent is None else transform_indices[parent]
        need(p==UINT32_MAX or p<i,"stage_forest_bad_owner_parent")
        t=row["transform_type"]
        owners.append((engine("GameObject")[1],p,int(row["active_self"]),
                       1 if t=="Transform" else 2,row["layer"],
                       tuple(tuple(row[k]) for k in ("position_words","rotation_words","scale_words"))))
        for comp in row["components"]:
            path,kind=comp["path_id"],comp["type"]
            key=None
            if kind=="MonoBehaviour":
                ptr=refs(nodes[path]).get("/m_Script",{})
                f,pid=ptr.get("file_id"),ptr.get("path_id")
                status=ptr.get("status")
                namespace=file if f==0 and status=="resolved_local" else ptr.get("target_file")
                need(type(f) is int and (f==0 and status=="resolved_local" or f>0 and status=="resolved_external")
                     and type(pid) is int and pid!=0 and isinstance(namespace,str) and namespace
                     and ptr.get("target_type")=="MonoScript","stage_forest_unverified_script_pointer")
                if f==0:
                    linked(ptr,nodes,{"MonoScript"})
                else:
                    need(namespace!=file,"stage_forest_unverified_external_script_namespace")
                key=(namespace,pid)
                v=mono_scripts.get(key)
                need(type(v) is tuple and len(v)==3 and all(type(k) is str for k in v)
                     and v[0] and v[2],"stage_forest_unverified_script_metadata")
                identity=("Assembly-CSharp.dll" if v[0]=="Assembly-CSharp" else v[0],*v[1:])
                need(identity in managed,"stage_forest_unmapped_managed_type")
                tag,size=managed[identity]
            else:
                tag,size=engine(kind)
            components.append((i,tag,size))
            component_paths.append(path)
            identities.append(key)
    paths=tuple(owner_paths+component_paths)
    lookup={path:i for i,path in enumerate(paths)}
    tags=[ENGINE_TAGS["GameObject"]]*len(owners)+[row[1] for row in components]
    slots,fixups,seen,fields=[],[],set(),set()
    for tag,field_path,offset,target_tag in reference_contracts:
        need(type(tag) is int and 0x02000000<tag<0x02b00000 and type(offset) is int
             and offset>=0 and offset%4==0 and type(target_tag) is int and target_tag in tags
             and type(field_path) is str and field_path.startswith("/")
             and field_path not in ("/m_GameObject","/m_Script")
             and (tag,offset) not in seen and (tag,field_path) not in fields,
             "stage_forest_bad_reference_contract")
        seen.add((tag,offset))
        fields.add((tag,field_path))
        matches=[(j,c[2]) for j,c in enumerate(components) if c[1]==tag]
        need(matches and len({s for _,s in matches})==1 and offset+4<=matches[0][1],
             "stage_forest_bad_reference_layout")
        slot_index=len(slots)
        slots.append((tag,matches[0][1],offset,target_tag))
        for j,_ in matches:
            path=component_paths[j]
            need(nodes[path]["status"] in ("decoded","script_generated"),"stage_forest_unverified_script_payload")
            ptr=refs(nodes[path]).get(field_path)
            need(isinstance(ptr,dict) and type(ptr.get("file_id")) is int
                 and type(ptr.get("path_id")) is int,"stage_forest_bad_serialized_reference")
            dest=linked(ptr,nodes,allow_null=True)
            need(dest is None or dest in lookup and tags[lookup[dest]]==target_tag,
                 "stage_forest_incompatible_reference_target")
            fixups.append((lookup[path],slot_index,UINT32_MAX if dest is None else lookup[dest]))
    need(len(slots)<=1024 and len(fixups)<=1024,"stage_forest_reference_capacity")
    names=[]
    for row in owner_rows:
        raw=row["name"].encode("utf-16le")
        need(len(raw)<=4096,"stage_forest_owner_name_capacity")
        names.append(tuple(raw[i]|raw[i+1]<<8 for i in range(0,len(raw),2)))
    return SceneForestBatch(len(plan["roots"]),tuple(owners),tuple(components),tuple(slots),tuple(fixups),
                            paths,tuple(identities),tuple(names))


def bind_original_root_pack(installation, **abi):
    """Read original private source; never accept a caller-provided MonoScript map."""
    data=data_directory(installation)
    source=data/"level12"
    managed=data/"Managed"
    original=managed/"Assembly-CSharp.dll"
    need(source.is_file() and not source.is_symlink(),"stage_forest_unverified_serialized_file")
    need(managed.is_dir() and not managed.is_symlink() and original.is_file() and not original.is_symlink(),
         "stage_forest_unverified_managed_file")
    def digest(path):
        with path.open("rb") as fh:
            return hashlib.file_digest(fh,"sha256").hexdigest()
    before=digest(source)
    image=digest(original)
    need(image==abi.get("assembly_sha256"),"stage_forest_wrong_abi_source")
    scripts={}
    graph=stage_graph(installation,"12",generate_script_fields=True,private_scene_scripts=scripts)
    need(before==digest(source),"stage_forest_serialized_file_changed")
    need(image==digest(original),"stage_forest_managed_file_changed")
    return bind_forest(graph,mono_scripts=scripts,**abi)


def render_private_forest_source(batch):
    """Serialize a trusted batch as a linkable 3DS unit without Python at runtime.

    The unit is private and is deliberately no admission receipt. Only
    numeric layout/pose/fixup and UTF-16 name data are emitted, never raw IDs.
    """
    need(type(batch) is SceneForestBatch and 0<batch.roots<=len(batch.owners)<=256
         and len(batch.owners)<=len(batch.components)<=256
         and len(batch.slots)<=1024 and len(batch.fixups)<=1024
         and len(batch.owner_names)==len(batch.owners),
         "stage_forest_invalid_native_batch")
    def word(v):
        if type(v) is tuple:
            return "{"+",".join(word(x) for x in v)+"}"
        need(type(v) is int and 0<=v<=UINT32_MAX,"stage_forest_invalid_native_word")
        return f"0x{v:08x}u"

    lines=['/* PRIVATE: generated from one verified Cuphead installation. Do not distribute. */',
           '#include "cuphead_root_pack_source.h"',
           '#include "cuphead_prefab_materialize.h"',
           '#include "cuphead_object_arena.h"',
           '#include "cuphead_managed_string.h"']
    def array(ctype,name,rows):
        if not rows:
            return "0,0u"
        lines.append(f"static const {ctype} {name}[] = {{")
        lines.extend("    "+word(r)+"," for r in rows)
        lines.append("};")
        return f"{name},{len(rows)}u"

    owners=array("CupPrefabOwnerSpec","owner_specs",batch.owners)
    components=array("CupPrefabComponentSpec","component_specs",batch.components)
    slots=array("CupPrefabReferenceSlot","reference_slots",batch.slots)
    fixups=array("CupPrefabReferenceFixup","reference_fixups",batch.fixups)
    name_data, name_spans=[],[]
    for name in batch.owner_names:
        need(type(name) is tuple and len(name)<=2048 and all(type(x) is int and 0<=x<=65535 for x in name),
             "stage_forest_invalid_owner_name")
        name_spans.append((len(name_data),len(name)))
        name_data.extend(name)
    lines.append("static const uint16_t owner_name_units[] = "+word(tuple(name_data) or (0,))+";")
    lines.append("static const uint32_t owner_name_spans[][2] = "+word(tuple(name_spans))+";")
    lines.extend([
        f"const CupRootPackStructureInfo cup_root_pack_source_info = "
        f"{{{batch.roots}u,{len(batch.owners)}u,{len(batch.components)}u}};",
        "const CupSceneForestContract cup_root_pack_forest_contract = "
        f"{{12u,{batch.roots}u,{len(batch.owners)}u,{len(batch.components)}u,owner_specs,component_specs}};",
        "int cup_root_pack_materialize_structure(uint32_t generation,",
        "    unsigned char **owners, uint32_t owner_count,",
        "    unsigned char **components, uint32_t component_count)",
        "{",
        "    if (owner_count != cup_root_pack_source_info.owner_count ||",
        "        component_count != cup_root_pack_source_info.component_count ||",
        "        !owners || !components || !generation || generation!=cup_rt_generation()) return 0;",
        f"    const unsigned char *names[{len(batch.owners)}];",
        "    for (uint32_t i=0;i<owner_count;++i) {",
        "        names[i]=cup_rt_intern_string(owner_name_units+owner_name_spans[i][0],owner_name_spans[i][1]);",
        "        if (!names[i]) return 0;",
        "    }",
        f"    return cup_u_materialize_scene_forest_with_names(generation,{owners},{components},",
        f"        cup_root_pack_source_info.root_count,{slots},{fixups},0,0,0,0,names,owners,components);",
        "}",
        "",
    ])
    return "\n".join(lines).encode("ascii")


def generate_private_forest_source(installation,output,**abi):
    """Build from the original install or reject before opening output."""
    batch=bind_original_root_pack(installation,**abi)
    exclusive_write(output,render_private_forest_source(batch))
    return batch


def verify_scene_forest_arm11(batch,compiler):
    """Exercise the private original structure unit without exposing strings."""
    try:
        from .cuphead_player_template_native import run_private_arm11
    except ImportError:
        from cuphead_player_template_native import run_private_arm11
    source=render_private_forest_source(batch).decode("ascii")
    owners,components=len(batch.owners),len(batch.components)
    source+=r"""
#include "cuphead_unity_create.h"
static _Alignas(8) unsigned char arena[512u*1024u];
static unsigned char *verification_owners[@owners@u],*verification_components[@components@u];

int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena) ||
        !cup_root_pack_materialize_structure(cup_rt_generation(),verification_owners,@owners@u,
                                             verification_components,@components@u)) return 1;
    for (uint32_t i=0;i<@owners@u;++i) {
        const unsigned char *name;
        uint32_t units;
        if (!cup_u_read_named_gameobject(verification_owners[i],&name) ||
            !cup_rt_string_length(name,&units) || units!=owner_name_spans[i][1]) return 2;
        for (uint32_t j=0;j<units;++j) {
            uint16_t word;
            if (!cup_rt_string_char_at(name,j,&word) ||
                word!=owner_name_units[owner_name_spans[i][0]+j]) return 3;
        }
    }
    for (uint32_t i=0;i<@components@u;++i) {
        unsigned char *owner;
        if (!cup_rt_matches_payload(verification_components[i],component_specs[i].exact_native_tag,
                                    component_specs[i].payload_bytes) ||
            !cup_u_read_component_gameobject(verification_components[i],&owner) ||
            owner!=verification_owners[component_specs[i].owner_index]) return 4;
    }
    return 0;
}
""".replace("@owners@",str(owners)).replace("@components@",str(components))
    run_private_arm11(source,compiler,extra_sources=("cuphead_prefab_materialize.c",
                      "cuphead_prefab_reference_boot.c","cuphead_managed_string.c"))
