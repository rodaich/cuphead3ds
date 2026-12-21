"""Private Root Pack to native forest binding; no lifecycle or external fixups."""
from dataclasses import dataclass, field, replace
import hashlib
import re

try:
    from .cuphead_levels_private_data import exclusive_write
    from .cuphead_prefab_binding import ENGINE_TAGS, UINT32_MAX, size_ok, register_authoritative_components, managed_layout_index
    from .cuphead_prefab_scalar_source import KINDS, source_scalars
    from .cuphead_stage_world_plan import build_plan, bits, linked, refs, need
    from .cuphead_stage_graph import stage_graph
    from .cuphead_stage_index import data_directory
except ImportError:
    from cuphead_levels_private_data import exclusive_write
    from cuphead_prefab_binding import ENGINE_TAGS, UINT32_MAX, size_ok, register_authoritative_components, managed_layout_index
    from cuphead_prefab_scalar_source import KINDS, source_scalars
    from cuphead_stage_world_plan import build_plan, bits, linked, refs, need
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
    scalar_slots: tuple = field(default=(),repr=False)
    scalar_writes: tuple = field(default=(),repr=False)
    level_stats_payload: tuple = field(default=(),repr=False)
    legacy_layers: tuple = field(default=(),repr=False)
    build_index: int = 12
    behaviour_rows: tuple = field(default=(),repr=False)
    camera_rows: tuple = field(default=(),repr=False)
    listener_rows: tuple = field(default=(),repr=False)
    boot_camera_render: tuple = field(default=(),repr=False)
    canvas_rows: tuple = field(default=(),repr=False)
    rect_rows: tuple = field(default=(),repr=False)
    canvas_groups: tuple = field(default=(),repr=False)
    canvas_renderers: tuple = field(default=(),repr=False)


def bind_level_stats_payload(batch, layouts, assembly_sha256):
    """Bind the event slots to the sole matching original forest component."""
    try:
        from .cuphead_stats_level_events_proof import StatsLevelEventsError, prove_veggies_event_slots
    except ImportError:
        from tools.cuphead_builder.cuphead_stats_level_events_proof import StatsLevelEventsError, prove_veggies_event_slots
    exact = [layout for layout in layouts
             if layout.get("authoritative_component", {}).get("typedef_token")==0x020002ed]
    if len(exact)==1:
        try:
            slot = prove_veggies_event_slots(exact[0], assembly_sha256)
        except StatsLevelEventsError:
            pass
        else:
            matches = [(tag, size) for _, tag, size in batch.components if tag==slot[0]]
            if matches==[slot[:2]]:
                return replace(batch, level_stats_payload=slot)
    return replace(batch, level_stats_payload=())


def bind_source_scalars(graph,batch,layouts,assembly_sha256):
    """Attach only exact-width words from freshly decoded custom script fields."""
    nodes={node["path_id"]:node for node in graph["objects"]}
    known={}
    for layout in layouts:
        cap=layout.get("authoritative_component",{})
        tag,size=cap.get("typedef_token"),cap.get("instance_payload_bytes")
        if (layout.get("assembly_sha256")!=assembly_sha256 or cap.get("assembly_sha256")!=assembly_sha256
            or cap.get("abi")!="cuphead-arm32-source-component-v1"
            or type(tag) is not int or not 0x02000000<tag<0x02b00000 or not size_ok(size)):
            continue
        need(tag not in known,"stage_forest_duplicate_scalar_layout")
        candidates={}
        for row in layout.get("fields",{}).values():
            name=row.get("symbol","").rpartition("::")[2]
            # A shadowed name is ambiguous even when the other field is
            # not a scalar. Unity's tree supplies names, not CLR tokens.
            if name in candidates:
                candidates[name]=None
                continue
            kind=KINDS.get(row.get("signature_hex"))
            offset=row.get("offset")
            width=1 if kind==1 else 4
            candidates[name]=((tag,size,offset,kind) if kind and type(offset) is int and
                              0<=offset<=size-width and not offset%width and
                              re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*",name) and not name.startswith("m_")
                              else None)
        known[tag]=(size,candidates)
    nc=len(batch.owners)
    slots,writes,indices=[],[],{}
    for i,(_,tag,size) in enumerate(batch.components):
        if tag not in known:
            continue
        node=nodes[batch.member_paths[nc+i]]
        verified_size,candidates=known[tag]
        if node["status"]!="script_generated" or size!=verified_size:
            continue
        for name,(kind,bits) in sorted(source_scalars(node["fields"],node["fields"]).items()):
            slot=candidates.get(name)
            if slot is None or slot[3]!=kind:
                continue
            if slot not in indices:
                indices[slot]=len(slots)
                slots.append(slot)
            writes.append((nc+i,indices[slot],bits))
    need(len(slots)<=1024 and len(writes)<=1024,"stage_forest_scalar_capacity")
    return replace(batch,scalar_slots=tuple(slots),scalar_writes=tuple(writes))


def source_direct_reference_contracts(graph,batch,layouts,assembly_sha256):
    """Prove direct serialized references to exact cold wrappers.

    Only accept a field when every instance in the structural batch has an
    explicit local PPtr or authored null. Nonserialized fields, arrays,
    assets, managed polymorphism and unsupported target types stay outside
    this transaction. The layout arguments come from scoped raw CLR proof.
    """
    nodes={n["path_id"]:n for n in graph["objects"]}
    owner_count=len(batch.owners)
    tags=dict(zip(batch.member_paths,
                  [ENGINE_TAGS["GameObject"]]*owner_count+[row[1] for row in batch.components]))
    rows_by_tag={}
    for path,(_,tag,size) in zip(batch.member_paths[owner_count:],batch.components):
        rows_by_tag.setdefault(tag,[]).append((nodes[path],size))
    supported={f"UnityEngine.{kind}":kind for kind in ENGINE_TAGS}
    found={}
    for layout in layouts:
        cap=layout.get("authoritative_component",{})
        tag=cap.get("typedef_token")
        if tag not in rows_by_tag or layout.get("assembly_sha256")!=assembly_sha256 or (
            cap.get("assembly_sha256")!=assembly_sha256 or cap.get("abi")!="cuphead-arm32-source-component-v1"
        ):
            continue
        for field,shape in layout.get("reference_slot_shapes",{}).items():
            if shape.get("shape")!="class" or shape.get("width")!=4:
                continue
            ref=shape.get("raw_type_token")
            kind=supported.get(layout.get("external_types",{}).get(ref))
            if kind is not None:
                target_tag=ENGINE_TAGS[kind]
            elif (isinstance(ref,str) and re.fullmatch(r"0x02[0-9a-f]{6}",ref)
                  and ref in layout.get("ref_types",{})):
                # A same-image concrete TypeDef can bind to the exact registered
                # MonoScript on the target. A base declaration never implies
                # assignability, and no external managed class is inferred.
                target_tag=int(ref,16)
                if target_tag>=0x02b00000 or target_tag not in rows_by_tag:
                    continue
                kind="MonoBehaviour"
            else:
                continue
            slot=layout.get("fields",{}).get(field,{})
            owner,off,size=slot.get("owner_token"),slot.get("offset"),slot.get("object_size")
            if (owner!=f"0x{tag:08x}" or
                type(off) is not int or off<0 or off%4 or type(size) is not int or off+4>size):
                continue
            name=slot.get("symbol","").rpartition("::")[2]
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*",name) or name.startswith("m_"):
                continue
            path="/"+name
            observed=False
            for node,actual_size in rows_by_tag[tag]:
                ptr=refs(node).get(path)
                if (actual_size!=size or node["status"] not in ("decoded","script_generated") or
                    not isinstance(ptr,dict) or type(ptr.get("file_id")) is not int or
                    ptr["file_id"]!=0 or type(ptr.get("path_id")) is not int):
                    break
                if ptr["path_id"]==0 and ptr.get("status")=="null":
                    continue
                target=nodes.get(ptr["path_id"],{})
                if (ptr.get("status")!="resolved_local" or ptr.get("target_type")!=kind or
                    target.get("type")!=kind or tags.get(ptr["path_id"])!=target_tag):
                    break
                observed=True
            else:
                # All-null columns need no write (cold memory is zero), and
                # they cannot establish the supported concrete native target.
                if observed:
                    key=(tag,off)
                    value=(tag,path,off,target_tag)
                    need(key not in found or found[key]==value,"stage_forest_reference_layout_conflict")
                    found[key]=value
    return tuple(found[k] for k in sorted(found))


def bind_forest(graph, *, mono_scripts, managed_capabilities, assembly_sha256, engine_sizes,
                reference_contracts=(), player_input_layout=None, boot=False, title=False, linked_ui=None):
    """Build exact CupPrefab rows from one raw scene graph and independent ABIs.

    Reference contracts are (declaring native tag, exact PPtr field path,
    payload offset, concrete target tag); a contract applies to every
    instance of that type. Only addresses inside the admitted forest or
    canonical null may be entered in the native fixup transaction.
    """
    plan=build_plan(graph,boot=boot,title=title)
    nodes={n["path_id"]:n for n in graph["objects"]}
    owner_rows=[o for group in plan["roots"] for o in group["owners"]]
    owner_paths=[o["game_object"] for o in owner_rows]
    transform_indices={o["transform"]:i for i,o in enumerate(owner_rows)}
    need(type(assembly_sha256) is str and re.fullmatch(r"[0-9a-f]{64}",assembly_sha256)
         and type(mono_scripts) is dict,"stage_forest_bad_layout_provenance")
    managed=managed_layout_index((player_input_layout,),assembly_sha256) if player_input_layout is not None else {}
    register_authoritative_components(managed_capabilities,assembly_sha256,managed)
    if linked_ui is not None:
        from .cuphead_boot_prefab_abi import verify_ui_storage_layouts
        need(title and isinstance(linked_ui,tuple) and len(linked_ui)==2,
             "stage_forest_wrong_linked_ui_scope")
        digest,proofs=linked_ui
        identities=verify_ui_storage_layouts(proofs,digest)
        used_tags={tag for tag,_ in managed.values()}
        for (namespace,name),tag,size in identities.values():
            need(tag not in used_tags,"stage_forest_wrong_linked_ui_scope")
            managed[("UnityEngine.UI.dll",namespace,name)]=(tag,size)
            used_tags.add(tag)
    need(type(engine_sizes) is dict and set(engine_sizes)<=set(ENGINE_TAGS)
         and all(size_ok(s) for s in engine_sizes.values()),"stage_forest_bad_engine_layouts")

    def engine(kind):
        need(kind in engine_sizes,"stage_forest_unmapped_engine_type")
        return ENGINE_TAGS[kind],engine_sizes[kind]

    owners,components,component_paths,identities,legacy=[],[],[],[],[]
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
                module={"Assembly-CSharp":"Assembly-CSharp.dll","UnityEngine.UI":"UnityEngine.UI.dll"}.get(v[0],v[0])
                identity=(module,*v[1:])
                need(identity in managed,"stage_forest_unmapped_managed_type")
                tag,size=managed[identity]
            else:
                tag,size=engine(kind)
            if kind in {"GUILayer","FlareLayer"}:
                enabled=nodes[path]["fields"].get("m_Enabled")
                need(nodes[path]["status"]=="decoded" and type(enabled) in (int,bool) and enabled in (0,1),
                     "stage_forest_legacy_view_layer_flag_unverified")
                legacy.append((len(components),tag,int(enabled)))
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
                            paths,tuple(identities),tuple(names),legacy_layers=tuple(legacy),build_index=plan["build_index"])




def bind_title_behaviours(graph,batch):
    """Restore exact serialized MonoBehaviour.enabled words before callbacks."""
    need(batch.build_index==1 and graph.get("serialized_file")=="level1" and
         graph["scene"]["build_index"]==1,"stage_forest_wrong_source_variant")
    nodes={n["path_id"]:n for n in graph["objects"]}
    result=[]
    for i,((_,tag,_),path,identity) in enumerate(zip(batch.components,
            batch.member_paths[len(batch.owners):],batch.script_identities,strict=True)):
        node=nodes[path]
        if node["type"]!="MonoBehaviour":
            need(identity is None,"title_behaviour_scope_unverified")
            continue
        enabled=node["fields"].get("m_Enabled")
        need(identity is not None and 0x02000000<tag<0x02b00000 and
             node["status"] in ("script_header","script_generated","decoded") and
             type(enabled) in (int,bool) and enabled in (0,1),"title_behaviour_source_unverified")
        result.append((i,tag,int(enabled)))
    return replace(batch,behaviour_rows=tuple(result))

def bind_title_canvas(graph,batch):
    """Strict 2017 Canvas and RectTransform state, never zero-filled substitutes."""
    from .cuphead_boot_prefab_spatial import CANVAS_FLAGS,CANVAS_FLOATS,CANVAS_SIGNED,RECT_FIELDS
    from .cuphead_stage_view_state import bool_word,f32_word
    need(batch.build_index==1 and graph.get("serialized_file")=="level1" and
         graph["scene"]["build_index"]==1,"stage_forest_wrong_source_variant")
    nodes={n["path_id"]:n for n in graph["objects"]}
    owner_count=len(batch.owners)
    paths=batch.member_paths[owner_count:]
    cameras={path:i for i,(path,(_,tag,_)) in enumerate(zip(paths,batch.components,strict=True))
             if tag==ENGINE_TAGS["Camera"]}
    canvas,rects,groups,renderers=[],[],[],[]
    group_flags=("m_Enabled","m_Interactable","m_BlocksRaycasts","m_IgnoreParentGroups")
    def pointer(node,name):
        ptr=refs(node).get("/"+name)
        raw=node["fields"].get(name)
        need(isinstance(ptr,dict) and type(raw) is dict and set(raw)=={"m_FileID","m_PathID"} and
             all(type(v) is int for v in raw.values()) and
             (raw["m_FileID"],raw["m_PathID"])==(ptr.get("file_id"),ptr.get("path_id")),
             "title_ui_pointer_lineage")
        return ptr
    for i,(path,(owner,tag,size)) in enumerate(zip(paths,batch.components,strict=True)):
        node=nodes[path]
        kind,fields=node["type"],node["fields"]
        if kind not in ("Canvas","CanvasGroup","CanvasRenderer","RectTransform"):
            continue
        need(node["status"]=="decoded" and tag==ENGINE_TAGS[kind],"title_ui_unverified_wrapper")
        if kind=="RectTransform":
            need(size==4 and batch.owners[owner][3]==2,"title_ui_rect_scope")
            rects.append((owner,tuple(tuple(bits(fields,field,"xy")) for field in RECT_FIELDS)))
            continue
        need(linked(pointer(node,"m_GameObject"),nodes,{"GameObject"})==batch.member_paths[owner],
             "title_ui_wrong_owner")
        if kind=="CanvasRenderer":
            need(size==4 and set(fields)=={"m_GameObject"},"title_ui_renderer_schema")
            renderers.append(i)
            continue
        if kind=="CanvasGroup":
            need(size==8 and set(fields)=={"m_GameObject","m_Alpha",*group_flags},"title_ui_group_schema")
            enabled,interactable,blocks,ignore=(bool_word(fields[k]) for k in group_flags)
            groups.append((i,(enabled,f32_word(fields["m_Alpha"]),interactable,blocks,ignore)))
            continue
        need(size==56 and set(fields)=={"m_GameObject","m_Camera",*CANVAS_FLAGS,*CANVAS_FLOATS,
             *(key for key,_ in CANVAS_SIGNED)},"title_ui_canvas_schema")
        camera=linked(pointer(node,"m_Camera"),nodes,{"Camera"},allow_null=True)
        need(camera is None or camera in cameras,"title_ui_canvas_camera_scope")
        flags=tuple(bool_word(fields[k]) for k in CANVAS_FLAGS)
        signed=[]
        for k,width in CANVAS_SIGNED:
            value=fields[k]
            need(type(value) is int and -(1<<(width-1))<=value<(1<<(width-1)),"title_ui_canvas_word")
            signed.append(value&UINT32_MAX)
        canvas.append((i,UINT32_MAX if camera is None else cameras[camera],*flags,*signed,
                       *(f32_word(fields[k]) for k in CANVAS_FLOATS)))
    need(tuple(i for i,_ in rects)==tuple(i for i,r in enumerate(batch.owners) if r[3]==2),
         "title_ui_rect_scope")
    return replace(batch,canvas_rows=tuple(canvas),rect_rows=tuple(rects),
                   canvas_groups=tuple(groups),canvas_renderers=tuple(renderers))


def _bind_opening_view_state(graph,batch,build_index):
    """Bind exact Camera/AudioListener source rows by generated slot."""
    from .cuphead_stage_view_state import view_words
    need(batch.build_index==build_index and graph.get("serialized_file")==f"level{build_index}" and
         graph["scene"]["build_index"]==build_index,"stage_forest_wrong_source_variant")
    nodes={n["path_id"]:n for n in graph["objects"]}
    cameras,listeners=[],[]
    for i,((_,tag,size),path) in enumerate(zip(batch.components,batch.member_paths[len(batch.owners):],strict=True)):
        node=nodes[path]
        kind=node["type"]
        if kind not in ("Camera","AudioListener"):
            continue
        need(tag==ENGINE_TAGS[kind] and size==(28 if kind=="Camera" else 4) and
             node["status"]=="decoded","title_view_unverified_wrapper")
        words=view_words(kind,node["fields"])
        if kind=="Camera":
            cameras.append((i,words))
        else:
            listeners.append((i,words[0]))
    return replace(batch,camera_rows=tuple(cameras),listener_rows=tuple(listeners))

def bind_title_view_state(graph,batch):
    return _bind_opening_view_state(graph,batch,1)


def bind_boot_view_state(graph,batch,private_camera):
    batch=_bind_opening_view_state(graph,batch,0)
    need(len(batch.camera_rows)<=1,"boot_camera_source_ambiguous")
    if not batch.camera_rows:
        return batch
    slot=batch.camera_rows[0][0]
    path=batch.member_paths[len(batch.owners)+slot]
    cameras=[n for n in graph["objects"] if n["path_id"]==path and n["type"]=="Camera"]
    need(len(cameras)==1,"boot_camera_source_ambiguous")
    key=("level0",path)
    need(type(private_camera) is dict and private_camera.keys()=={key},"boot_camera_source_missing")
    raw=private_camera[key]
    need(type(raw) is tuple and len(raw)==13 and all(type(v) is int and 0<=v<=UINT32_MAX for v in raw),
         "boot_camera_source_mismatch")
    return replace(batch,boot_camera_render=(slot,(*raw[:5],raw[5:9],raw[9:])))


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


def render_private_forest_source(batch, *, boot_receiver=None, title=False):
    """Serialize a trusted batch as a linkable 3DS unit without Python at runtime.

    The unit is private and is deliberately no admission receipt. Only
    numeric layout/pose/fixup and UTF-16 name data are emitted, never raw IDs.
    """
    need(type(batch) is SceneForestBatch and 0<batch.roots<=len(batch.owners)<=256
         and len(batch.owners)<=len(batch.components)<=256
         and len(batch.slots)<=1024 and len(batch.fixups)<=1024
         and len(batch.scalar_slots)<=1024 and len(batch.scalar_writes)<=1024
         and len(batch.owner_names)==len(batch.owners),
         "stage_forest_invalid_native_batch")
    def word(v):
        if type(v) is tuple:
            return "{"+",".join(word(x) for x in v)+"}"
        need(type(v) is int and 0<=v<=UINT32_MAX,"stage_forest_invalid_native_word")
        return f"0x{v:08x}u"

    boot=boot_receiver is not None
    need(type(title) is bool and not (title and (boot or batch.level_stats_payload)) and
         batch.build_index==(0 if boot else 1 if title else 12),
         "stage_forest_wrong_source_variant")
    if boot:
        need(type(boot_receiver) is int and 0<=boot_receiver<len(batch.components) and
             [i for i,(_,tag,_) in enumerate(batch.components) if tag==0x020003ee]==[boot_receiver] and
             not batch.level_stats_payload,"boot_forest_unverified_native_receiver")
    stem="cup_boot_scene" if boot else "cup_title_scene" if title else "cup_root_pack"
    info="CupBootSceneStructureInfo" if boot else "CupTitleSceneStructureInfo" if title else "CupRootPackStructureInfo"
    header={"cup_boot_scene":"cuphead_boot_scene_source.h","cup_title_scene":"cuphead_title_scene_source.h",
            "cup_root_pack":"cuphead_root_pack_source.h"}[stem]
    lines=['/* PRIVATE: generated from one verified Cuphead installation. Do not distribute. */',
           f'#include "{header}"',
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

    if batch.legacy_layers:
        lines.append('#include "cuphead_unity_scene_view_state.h"')
        for index,tag,enabled in batch.legacy_layers:
            need(type(index) is int and 0<=index<len(batch.components) and
                 tag in (ENGINE_TAGS["GUILayer"],ENGINE_TAGS["FlareLayer"]) and
                 batch.components[index][1:]==(tag,4) and type(enabled) is int and enabled in (0,1),
                 "stage_forest_bad_legacy_view_layer")
        need(len({row[0] for row in batch.legacy_layers})==len(batch.legacy_layers),
             "stage_forest_bad_legacy_view_layer")
        lines.append("static const uint32_t legacy_layers[][3] = "+word(batch.legacy_layers)+";")
    if batch.behaviour_rows:
        need(title and tuple(i for i,_,_ in batch.behaviour_rows)==tuple(
             i for i,identity in enumerate(batch.script_identities) if identity is not None) and
             all(batch.components[i][1]==tag and 0x02000000<tag<0x02b00000 and
                 type(enabled) is int and enabled in (0,1)
                 for i,tag,enabled in batch.behaviour_rows),"title_behaviour_scope_unverified")
        lines.append("static const uint32_t title_behaviours[][3] = "+word(batch.behaviour_rows)+";")
    views=batch.camera_rows or batch.listener_rows
    if views:
        need(boot or title,"stage_forest_wrong_source_variant")
        if not batch.legacy_layers:
            lines.append('#include "cuphead_unity_scene_view_state.h"')
        expected=tuple(i for i,(_,tag,_) in enumerate(batch.components) if tag==ENGINE_TAGS["Camera"])
        listeners=tuple(i for i,(_,tag,_) in enumerate(batch.components) if tag==ENGINE_TAGS["AudioListener"])
        need(tuple(i for i,_ in batch.camera_rows)==expected and
             tuple(i for i,_ in batch.listener_rows)==listeners and
             all(type(w) is tuple and len(w)==8 and w[0] in (0,1) and w[1] in (0,1) and
                 all(type(x) is int and x&0x7f800000!=0x7f800000 for x in w[2:7])
                 for _,w in batch.camera_rows) and all(w in (0,1) for _,w in batch.listener_rows),
             "title_view_unverified_wrapper")
        if batch.camera_rows:
            lines.append("static const struct {uint32_t slot; CupCameraAuthoredState state;} scene_cameras[] = "+
                         word(batch.camera_rows)+";")
        if batch.listener_rows:
            lines.append("static const uint32_t scene_listeners[][2] = "+word(batch.listener_rows)+";")
    if batch.boot_camera_render:
        slot,render=batch.boot_camera_render
        need(boot and len(batch.camera_rows)==1 and batch.camera_rows[0][0]==slot and
             type(render) is tuple and len(render)==7 and 1<=render[0]<=4 and
             all(type(v) is tuple and len(v)==4 for v in render[-2:]),
             "boot_camera_source_mismatch")
        lines.append("const CupBootCameraRenderSource cup_boot_camera_render_source = "+word((slot,render))+";")
    elif boot:
        need(not batch.camera_rows,"boot_camera_source_missing")
        lines.append("const CupBootCameraRenderSource cup_boot_camera_render_source = {.component_index=UINT32_MAX};")
    ui=batch.canvas_rows or batch.rect_rows or batch.canvas_groups or batch.canvas_renderers
    if ui:
        need(title,"stage_forest_wrong_source_variant")
        lines.append('#include "cuphead_boot_prefab_canvas.h"')
        expect=lambda kind:tuple(i for i,(_,tag,_) in enumerate(batch.components) if tag==ENGINE_TAGS[kind])
        rect_indices=tuple(owner for owner,_ in batch.rect_rows)
        need(tuple(r[0] for r in batch.canvas_rows)==expect("Canvas") and
             tuple(r[0] for r in batch.canvas_groups)==expect("CanvasGroup") and
             batch.canvas_renderers==expect("CanvasRenderer") and
             rect_indices==tuple(i for i,r in enumerate(batch.owners) if r[3]==2),
             "title_ui_catalog_inventory")
        if batch.canvas_rows:
            lines.append("static const CupBootCanvasViewRow title_canvas[] = "+word(batch.canvas_rows)+";")
        if batch.canvas_groups:
            lines.append("static const CupBootCanvasGroupRow title_canvas_groups[] = "+word(batch.canvas_groups)+";")
        if batch.canvas_renderers:
            lines.append("static const uint32_t title_canvas_renderers[] = "+word(batch.canvas_renderers)+";")
        if batch.rect_rows:
            lines.append("static const CupRectAuthoredWords title_rect_rows[] = "+
                         word(tuple(w for _,w in batch.rect_rows))+";")
            rect_slots={i:ix for ix,i in enumerate(rect_indices)}
            pointers=tuple(f"&title_rect_rows[{rect_slots[i]}]" if i in rect_slots else "0"
                           for i in range(len(batch.owners)))
            lines.append("static const CupRectAuthoredWords *const title_rects[] = {"+",".join(pointers)+"};")
        if batch.canvas_groups or batch.canvas_renderers:
            groups="title_canvas_groups" if batch.canvas_groups else "0"
            renderers="title_canvas_renderers" if batch.canvas_renderers else "0"
            lines.append(f"static const CupBootCanvasCatalog title_ui_catalog = "
                         f"{{{groups},{len(batch.canvas_groups)}u,{renderers},{len(batch.canvas_renderers)}u}};")
    descriptor=batch.level_stats_payload
    if descriptor:
        need(type(descriptor) is tuple and len(descriptor)==4 and
             all(type(x) is int for x in descriptor),
             "stage_forest_invalid_event_layout")
        tag,size,win,lose=descriptor
        need(tag==0x020002ed and 8<=size<=65532 and not (size|win|lose)&3 and
             0<=win<=size-4 and 0<=lose<=size-4 and win!=lose and
             [(t,n) for _,t,n in batch.components if t==tag]==[(tag,size)],
             "stage_forest_invalid_event_layout")
        lines.append("static const CupLevelStatsPayload level_stats_payload = "+word(descriptor)+";")
    if not boot and not title:
        lines.append("const CupLevelStatsPayload *const cup_root_pack_level_stats_payload = "+
                     ("&level_stats_payload;" if descriptor else "0;"))

    owners=array("CupPrefabOwnerSpec","owner_specs",batch.owners)
    components=array("CupPrefabComponentSpec","component_specs",batch.components)
    slots=array("CupPrefabReferenceSlot","reference_slots",batch.slots)
    fixups=array("CupPrefabReferenceFixup","reference_fixups",batch.fixups)
    scalar_slots=array("CupPrefabScalarSlot","scalar_slots",batch.scalar_slots)
    scalar_writes=array("CupPrefabScalarWrite","scalar_writes",batch.scalar_writes)
    name_data, name_spans=[],[]
    for name in batch.owner_names:
        need(type(name) is tuple and len(name)<=2048 and all(type(x) is int and 0<=x<=65535 for x in name),
             "stage_forest_invalid_owner_name")
        name_spans.append((len(name_data),len(name)))
        name_data.extend(name)
    lines.append("static const uint16_t owner_name_units[] = "+word(tuple(name_data) or (0,))+";")
    lines.append("static const uint32_t owner_name_spans[][2] = "+word(tuple(name_spans))+";")
    entry="cup_u_materialize_original_boot_structure" if ui else "cup_u_materialize_scene_forest_with_names"
    ui_args=""
    if ui:
        canvas="title_canvas" if batch.canvas_rows else "0"
        rects="title_rects" if batch.rect_rows else "0"
        catalog="&title_ui_catalog" if batch.canvas_groups or batch.canvas_renderers else "0"
        ui_args=f"{canvas},{len(batch.canvas_rows)}u,{rects},{catalog},"
    lines.extend([
        f"const {info} {stem}_source_info = "
        f"{{{batch.roots}u,{len(batch.owners)}u,{len(batch.components)}u"
        +(f",{boot_receiver}u" if boot else "")+"};",
        f"const CupSceneForestContract {stem}_forest_contract = "
        f"{{{batch.build_index}u,{batch.roots}u,{len(batch.owners)}u,{len(batch.components)}u,owner_specs,component_specs}};",
        f"int {stem}_materialize_structure(uint32_t generation,",
        "    unsigned char **owners, uint32_t owner_count,",
        "    unsigned char **components, uint32_t component_count)",
        "{",
        f"    if (owner_count != {stem}_source_info.owner_count ||",
        f"        component_count != {stem}_source_info.component_count ||",
        "        !owners || !components || !generation || generation!=cup_rt_generation()) return 0;",
        f"    const unsigned char *names[{len(batch.owners)}];",
        "    for (uint32_t i=0;i<owner_count;++i) {",
        "        names[i]=cup_rt_intern_string(owner_name_units+owner_name_spans[i][0],owner_name_spans[i][1]);",
        "        if (!names[i]) return 0;",
        "    }",
        f"    if (!{entry}(generation,{owners},{components},",
        f"        {stem}_source_info.root_count,{slots},{fixups},{scalar_slots},{scalar_writes},names,{ui_args}owners,components)) return 0;",
        *([
            "    for (uint32_t i=0;i<sizeof(legacy_layers)/sizeof(legacy_layers[0]);++i)",
            "        if (!cup_u_publish_legacy_view_layer(components[legacy_layers[i][0]],",
            "            legacy_layers[i][1],legacy_layers[i][2])) return 0;",
        ] if batch.legacy_layers else []),
        *([
            "    CupAuthoredBehaviour flags[sizeof(title_behaviours)/sizeof(title_behaviours[0])];",
            "    for (uint32_t i=0;i<sizeof(flags)/sizeof(flags[0]);++i)",
            "        flags[i]=(CupAuthoredBehaviour){components[title_behaviours[i][0]],",
            "                         title_behaviours[i][1],title_behaviours[i][2]};",
            "    if (!cup_u_restore_authored_behaviour_batch(generation,flags,sizeof(flags)/sizeof(flags[0]))) return 0;",
        ] if batch.behaviour_rows else []),
        *([
            "    for (uint32_t i=0;i<sizeof(scene_cameras)/sizeof(scene_cameras[0]);++i)",
            "        if (!cup_u_publish_camera_state(components[scene_cameras[i].slot],&scene_cameras[i].state)) return 0;",
        ] if batch.camera_rows else []),
        *([
            "    for (uint32_t i=0;i<sizeof(scene_listeners)/sizeof(scene_listeners[0]);++i)",
            "        if (!cup_u_publish_audio_listener_enabled(components[scene_listeners[i][0]],scene_listeners[i][1])) return 0;",
        ] if batch.listener_rows else []),
        "    return 1;",
        "}",
        "",
    ])
    if boot:
        lines.extend([
            "int cup_boot_scene_publish(const CupVerifiedSceneForestInstance *scene,unsigned char **receiver)",
            "{",
            "    return cup_scene_boot_publish_forest(&cup_boot_scene_forest_contract,scene,",
            "        cup_boot_scene_source_info.receiver_component_index,receiver);",
            "}",
            "",
        ])
    return "\n".join(lines).encode("ascii")


def generate_private_forest_source(installation,output,**abi):
    """Build from the original install or reject before opening output."""
    batch=bind_original_root_pack(installation,**abi)
    exclusive_write(output,render_private_forest_source(batch))
    return batch


def verify_scene_forest_arm11(batch,compiler, *, boot_receiver=None,title=False):
    """Exercise the private original structure unit without exposing strings."""
    try:
        from .cuphead_player_template_native import run_private_arm11
    except ImportError:
        from cuphead_player_template_native import run_private_arm11
    source=render_private_forest_source(batch,boot_receiver=boot_receiver,title=title).decode("ascii")
    owners,components=len(batch.owners),len(batch.components)
    if boot_receiver is not None:
        source+=r"""
static int order_fixture(const CupSceneComponentRow *rows,uint32_t n,uint32_t *out,void *ctx) {
    if (!rows || !out || ctx) return 0;
    for (uint32_t i=0;i<n;++i) out[i]=i;
    return 1;
}
"""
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
    if title:
        source=source.replace("cup_root_pack_materialize_structure","cup_title_scene_materialize_structure")
        source=source.replace("    for (uint32_t i=0;i<@owners@u;++i) {".replace("@owners@",str(owners)),
                              "    if (cup_title_scene_forest_contract.build_index!=1u) return 13;\n"
                              + "    for (uint32_t i=0;i<@owners@u;++i) {".replace("@owners@",str(owners)),1)
    if boot_receiver is not None:
        source=source.replace("cup_root_pack_materialize_structure","cup_boot_scene_materialize_structure")
        before,marker,after=source.rpartition("    return 0;")
        need(bool(marker),"boot_forest_missing_fixture_exit")
        source=before+"""
    if (cup_boot_scene_forest_contract.build_index!=0u ||
        cup_rt_typeof(verification_components[cup_boot_scene_source_info.receiver_component_index])
            !=0x020003eeu) return 9;
    static uint8_t flags[@components@];
    static uint32_t root_order[@roots@];
    for (uint32_t i=0;i<@roots@u;++i) root_order[i]=@roots@u-i-1u;
    CupVerifiedSceneForestInstance scene={
        cup_rt_generation(),0u,@owners@u,@components@u,verification_owners,verification_components,
        flags,0,0,root_order,@roots@u,
    };
    unsigned char *receiver=0, *transform=0, *owner=0;
    if (cup_boot_scene_publish(&scene,&receiver) || receiver ||
        cup_u_scene_membership_world_revision(scene.generation)) return 10;
    scene.order=order_fixture;
    scene.loader_handle=1u;
    if (cup_boot_scene_publish(&scene,&receiver) || receiver) return 11;
    scene.loader_handle=0;
    const uint32_t start_owner=component_specs[cup_boot_scene_source_info.receiver_component_index].owner_index;
    if (!cup_u_publish_gameobject_active_self(verification_owners[start_owner],0u) ||
        cup_boot_scene_publish(&scene,&receiver) || receiver ||
        cup_u_scene_membership_world_revision(scene.generation) ||
        !cup_u_publish_gameobject_active_self(verification_owners[start_owner],1u)) return 13;
    if (@roots@u>1u) {
        uint32_t first=root_order[0];
        root_order[0]=root_order[1];
        if (cup_boot_scene_publish(&scene,&receiver) || receiver ||
            cup_u_scene_membership_world_revision(scene.generation)) return 14;
        root_order[0]=first;
    }
    if (!cup_boot_scene_publish(&scene,&receiver) ||
        receiver!=verification_components[cup_boot_scene_source_info.receiver_component_index] ||
        !cup_u_read_component_gameobject(receiver,&owner) ||
        !(transform=cup_u_get_transform(owner,CUP_NATIVE_TRANSFORM)) ||
        !cup_u_scene_contains_live(scene.generation,receiver,0x020003eeu,transform) ||
        cup_u_scene_membership_world_revision(scene.generation)!=1u ||
        cup_boot_scene_publish(&scene,&receiver)) return 12;
    unsigned char *published_roots[@roots@],*grouped_roots[@roots@];
    uint32_t n=0, grouped=0;
    if (!cup_u_scene_membership_copy_roots(scene.generation,published_roots,@roots@u,&n) ||
        n!=@roots@u) return 15;
    for (uint32_t i=0;i<@owners@u;++i)
        if (owner_specs[i].parent_owner_index==UINT32_MAX)
            grouped_roots[grouped++]=verification_owners[i];
    for (uint32_t i=0;i<n;++i)
        if (published_roots[i]!=grouped_roots[root_order[i]]) return 16;
""".replace("@owners@",str(owners)).replace("@components@",str(components)).replace("@roots@",str(batch.roots))+marker+after
    if batch.legacy_layers:
        before,marker,after=source.rpartition("    return 0;")
        source=before+"""
    for (uint32_t i=0;i<sizeof(legacy_layers)/sizeof(legacy_layers[0]);++i) {
        uint32_t enabled=2u;
        if (!cup_u_read_legacy_view_layer(verification_components[legacy_layers[i][0]],
                legacy_layers[i][1],&enabled) || enabled!=legacy_layers[i][2]) return 17;
    }
"""+marker+after
    if batch.scalar_writes:
        checks=r"""
    for (uint32_t i=0;i<sizeof(scalar_writes)/sizeof(scalar_writes[0]);++i) {
        const CupPrefabScalarWrite *write=&scalar_writes[i];
        const CupPrefabScalarSlot *slot=&scalar_slots[write->slot_index];
        const unsigned char *field=verification_components[write->source_index-@owners@u]+slot->offset;
        uint32_t value=field[0];
        if (slot->kind!=CUP_PREFAB_BOOL)
            for (uint32_t j=1;j<4;++j) value|=(uint32_t)field[j]<<(8u*j);
        if (value!=write->bits) return 6;
    }
""".replace("@owners@",str(owners))
        prefix,marker,tail=source.rpartition("    return 0;")
        need(bool(marker),"stage_forest_missing_fixture_exit")
        source=prefix+checks+marker+tail
    if batch.level_stats_payload:
        index=next(i for i,(_,tag,_) in enumerate(batch.components)
                   if tag==batch.level_stats_payload[0])
        checks=r"""
    const CupLevelStatsPayload *layout=cup_root_pack_level_stats_payload;
    const unsigned char *level=verification_components[@index@u];
    if (!layout || !cup_rt_matches_payload(level,layout->concrete_tag,layout->payload_bytes))
        return 7;
    for (uint32_t j=0;j<4;++j)
        if (level[layout->win_offset+j] || level[layout->lose_offset+j]) return 8;
""".replace("@index@",str(index))
        prefix,marker,tail=source.rpartition("    return 0;")
        need(bool(marker),"stage_forest_missing_fixture_exit")
        source=prefix+checks+marker+tail
    if batch.fixups:
        checks=r"""
    for (uint32_t i=0;i<sizeof(reference_fixups)/sizeof(reference_fixups[0]);++i) {
        const CupPrefabReferenceFixup *write=&reference_fixups[i];
        const unsigned char *src=write->source_index<@owners@u?
            verification_owners[write->source_index]:
            verification_components[write->source_index-@owners@u];
        const unsigned char *field=src+reference_slots[write->slot_index].offset;
        const unsigned char *target=write->target_index==UINT32_MAX?0:
            (write->target_index<@owners@u?verification_owners[write->target_index]:
                verification_components[write->target_index-@owners@u]);
        uint32_t value=0;
        for (uint32_t j=0;j<4;++j) value|=(uint32_t)field[j]<<(8u*j);
        if (value!=(uintptr_t)target) return 5;
    }
""".replace("@owners@",str(owners))
        prefix,marker,tail=source.rpartition("    return 0;")
        need(bool(marker),"stage_forest_missing_fixture_exit")
        source=prefix+checks+marker+tail
    view_checks=""
    if batch.behaviour_rows:
        view_checks+=r"""
    for (uint32_t i=0;i<sizeof(title_behaviours)/sizeof(title_behaviours[0]);++i) {
        uint32_t enabled;
        const unsigned char *receiver=verification_components[title_behaviours[i][0]];
        if (!cup_u_read_authored_behaviour_enabled(receiver,&enabled) || enabled!=title_behaviours[i][2] ||
            !cup_u_read_current_behaviour_enabled(receiver,&enabled) || enabled!=title_behaviours[i][2]) return 16;
    }
"""

    if batch.camera_rows:
        view_checks+=r"""
    for (uint32_t i=0;i<sizeof(scene_cameras)/sizeof(scene_cameras[0]);++i) {
        CupCameraAuthoredState state;
        const CupCameraAuthoredState *expected=&scene_cameras[i].state;
        if (!cup_u_read_camera_state(verification_components[scene_cameras[i].slot],&state) ||
            state.enabled!=expected->enabled || state.orthographic!=expected->orthographic ||
            state.orthographic_size!=expected->orthographic_size || state.fov!=expected->fov ||
            state.near_clip!=expected->near_clip || state.far_clip!=expected->far_clip ||
            state.depth!=expected->depth || state.culling_mask!=expected->culling_mask) return 14;
    }
"""
    if batch.listener_rows:
        view_checks+=r"""
    for (uint32_t i=0;i<sizeof(scene_listeners)/sizeof(scene_listeners[0]);++i) {
        uint32_t enabled;
        if (!cup_u_read_audio_listener_enabled(verification_components[scene_listeners[i][0]],&enabled) ||
            enabled!=scene_listeners[i][1]) return 15;
    }
"""
    if batch.canvas_rows:
        view_checks+=r"""
    for (uint32_t i=0;i<sizeof(title_canvas)/sizeof(title_canvas[0]);++i) {
        const CupBootCanvasViewRow *row=&title_canvas[i];
        uint32_t words[CUP_CANVAS_WORD_COUNT];
        const unsigned char *camera,*want=row->camera_index==UINT32_MAX?0:verification_components[row->camera_index];
        const uint32_t exact[]={row->enabled,row->pixel_perfect,row->receives_events,row->override_sorting,
            row->override_pixel_perfect,row->render_mode,row->additional_shader_channels,row->sorting_layer_id,
            row->sorting_order,row->target_display,row->plane_distance_bits,row->sorting_bucket_normalized_size_bits};
        if (!cup_u_read_canvas(verification_components[row->component_index],&words,&camera) || camera!=want)
            return 18;
        for (uint32_t j=0;j<CUP_CANVAS_WORD_COUNT;++j)
            if (words[j]!=exact[j]) return 18;
    }
"""
    if batch.rect_rows:
        view_checks+=r"""
    for (uint32_t i=0;i<sizeof(title_rects)/sizeof(title_rects[0]);++i) {
        CupRectAuthoredWords words;
        const unsigned char *transform=cup_u_get_transform(verification_owners[i],CUP_NATIVE_TRANSFORM);
        if (!transform || !!cup_u_read_authored_rect(transform,&words)!=!!title_rects[i]) return 19;
        if (title_rects[i]) for (uint32_t j=0;j<5;++j) for (uint32_t k=0;k<2;++k)
            if (words[j][k]!=(*title_rects[i])[j][k]) return 19;
    }
"""
    if batch.canvas_groups:
        view_checks+=r"""
    for (uint32_t i=0;i<sizeof(title_canvas_groups)/sizeof(title_canvas_groups[0]);++i) {
        CupCanvasGroupAuthored state;
        const CupBootCanvasGroupRow *row=&title_canvas_groups[i];
        const CupCanvasGroupAuthored *want=&row->state;
        if (!cup_u_read_canvas_group(verification_components[row->component_index],&state) ||
            state.enabled!=want->enabled || state.alpha!=want->alpha || state.interactable!=want->interactable ||
            state.blocks_raycasts!=want->blocks_raycasts || state.ignore_parent_groups!=want->ignore_parent_groups)
            return 20;
    }
"""
    if view_checks:
        prefix,marker,tail=source.rpartition("    return 0;")
        need(bool(marker),"stage_forest_missing_fixture_exit")
        source=prefix+view_checks+marker+tail
    extra=("cuphead_prefab_materialize.c","cuphead_prefab_reference_boot.c","cuphead_managed_string.c")
    if batch.legacy_layers or batch.camera_rows or batch.listener_rows or batch.canvas_rows or batch.canvas_groups:
        extra+=("cuphead_unity_scene_view_state.c",)
    if boot_receiver is not None:
        extra+=("cuphead_scene_destination_world.c","cuphead_scene_destination_async.c",
                "cuphead_scene_membership.c","cuphead_scene_handoff.c")
    run_private_arm11(source,compiler,extra_sources=extra)
