"""Materialize the original AudioNoiseHandler hierarchy and authored audio state."""
from pathlib import Path

from .cuphead_boot_noise_source import NOISE
from .cuphead_boot_prefab_spatial import bind_spatial
from .cuphead_original_boot_scene import file_sha
from .cuphead_stage_audio_curve_source import CURVES,curve_words
from .cuphead_stage_audio_source_state import LINKS,reference_status,scalar_words
from .cuphead_stage_graph import script_header
from .cuphead_startup_prefab_source import CHILD,COMPONENT,need,numbered,one_ref,prefab_node,resolve

MANAGER_TAG=0x020003c9
MANAGER_KIND="AudioManagerComponent"
KINDS=("Transform","AudioSource","MonoBehaviour",MANAGER_KIND)


# Only aggregate engine class counts leave the private work area. Keep
# pointers, component names, script identities and serialized values private.
def inventory_summary(resources,receipt,startup_owners):
    owner,target=tuple(receipt["owner"]),tuple(receipt["component"])
    node=prefab_node(resources.resolver,owner)
    edges=numbered(node,COMPONENT)
    need(node["type"]=="GameObject" and node["status"]=="decoded" and 0<len(edges)<=64,
         "noise_leaf_unverified_component_inventory")
    components=[resolve(owner,edge) for edge in edges]
    in_startup=sum(tuple(o["scope"])==owner for o in startup_owners)
    need(in_startup in (0,1) and len({scope for scope,_ in components})==len(edges) and
         (target,"MonoBehaviour") in components,"noise_leaf_unverified_component_inventory")
    approved=("Transform","RectTransform","AudioSource","MonoBehaviour","AudioListener","Animator")
    tallies=tuple(sum(k==kind for _,k in components) for kind in approved)
    transforms=[scope for scope,kind in components if kind in approved[:2]]
    parent=children=-1
    if len(transforms)==1:
        tree=resources.read(transforms[0])
        father=tree.get("m_Father")
        authored=tree.get("m_Children")
        if isinstance(father,dict) and all(type(father.get(k)) is int for k in ("m_FileID","m_PathID")):
            parent=int(father["m_FileID"]!=0 or father["m_PathID"]!=0)
        if isinstance(authored,list) and len(authored)<=64:
            children=len(authored)
    return (len(edges),in_startup,*tallies,len(edges)-sum(tallies),parent,children)



def source_topology(resources,data,receipt):
    """Follow exact serialized edges even when a child type is not yet supported."""
    from UnityPy.enums import ClassIDType
    root,target=tuple(receipt["owner"]),tuple(receipt["component"])
    known={kind.name:kind.value for kind in ClassIDType}
    transforms={"Transform","RectTransform"}
    seen=set()
    digests={}
    rows=[]
    component_count=0

    def read_node(scope):
        name=scope[0]
        p=data/name
        need(name==Path(name).name and p.is_file() and not p.is_symlink(),
             "noise_leaf_unverified_source")
        if name not in digests:
            digests[name]=file_sha(p)
        return prefab_node(resources.resolver,scope)

    def visit(owner,parent,parent_transform,expected_transform):
        nonlocal component_count
        need(owner not in seen and len(rows)<16,"noise_leaf_unverified_component_inventory")
        seen.add(owner)
        node=read_node(owner)
        comps=[resolve(owner,edge) for edge in numbered(node,COMPONENT)]
        positions=[scope for scope,kind in comps if kind in transforms]
        need(node["type"]=="GameObject" and node["status"]=="decoded" and len(positions)==1 and
             component_count+len(comps)<=48 and
             (parent is not None or (target,"MonoBehaviour") in comps),
             "noise_leaf_unverified_component_inventory")
        index=len(rows)
        rows.append({"scope":owner,"parent":parent,"components":[]})
        xform=positions[0]
        need(expected_transform is None or xform==expected_transform,"noise_leaf_unverified_root_transform")
        for scope,kind in comps:
            need(scope not in seen,"noise_leaf_unverified_component_inventory")
            seen.add(scope)
            comp=read_node(scope)
            need(comp["type"]==kind and
                 resolve(scope,one_ref(comp,"/m_GameObject"),{"GameObject"})[0]==owner,
                 "noise_leaf_unverified_component_owner")
            rows[index]["components"].append({"scope":scope,"kind":kind,"class_id":known.get(kind,0),
                                               "slot":component_count,"node":comp})
            component_count+=1
            if kind=="MonoBehaviour" and scope!=target:
                script_scope=resolve(scope,one_ref(comp,"/m_Script"),{"MonoScript"})[0]
                need(read_node(script_scope)["type"]=="MonoScript","noise_leaf_unverified_behaviour")
            if scope!=xform:
                continue
            father=one_ref(comp,"/m_Father")
            if parent is None:
                need(father["status"]=="null" and father["file_id"]==0 and father["path_id"]==0,
                     "noise_leaf_unverified_root_transform")
            else:
                need(resolve(scope,father,transforms)[0]==parent_transform,
                     "noise_leaf_unverified_root_transform")
            children=[resolve(scope,p,transforms)[0] for p in numbered(comp,CHILD)]
            raw=resources.read(scope).get("m_Children")
            need(isinstance(raw,list) and len(raw)==len(children) and len(children)<=15 and
                 len(set(children))==len(children),"noise_leaf_unverified_root_transform")
        for child in children:
            child_node=read_node(child)
            need(child_node["type"] in transforms,"noise_leaf_unverified_root_transform")
            child_owner=resolve(child,one_ref(child_node,"/m_GameObject"),{"GameObject"})[0]
            visit(child_owner,index,xform,child)

    visit(root,None,None,None)
    verify_sources(data,digests)
    return rows,digests


def verify_sources(data,digests):
    need(all(file_sha(data/scope)==digest for scope,digest in digests.items()),"noise_leaf_source_changed")


def authored_audio(resources,data,topology):
    """Validate authored audio independently of unsupported sibling components."""
    rows,digests=topology
    audio=[]
    for row in rows:
        for item in row["components"]:
            if item["kind"]!="AudioSource":
                continue
            comp=item["node"]
            need(comp["status"]=="decoded","noise_leaf_unverified_audio")
            state=resources.read(item["scope"])
            links={}
            for key,field,kind in LINKS:
                pointer=one_ref(comp,field)
                status=reference_status(pointer,kind)
                if key=="mixer" and status=="unknown":
                    status=reference_status(pointer,"AudioMixerGroupController")
                links[key]={"status":status,"pointer":pointer}
            audio.append({"slot":item["slot"],"scalars":scalar_words(state),
                          "curves":tuple(curve_words(state.get(k)) for k in CURVES),"links":links})
    need(bool(audio),"noise_leaf_unverified_audio")
    verify_sources(data,digests)
    return audio


def authored_audio_assets(resources,data,topology):
    """Resolve exact source clip and mixer identities, including the mixer graph.

    Each compiled reference is scoped to a single original file/object/class.
    This is not a runtime object and does not imply a decoded sound or mixer.
    """
    from .cuphead_prefab_sprite_links import follow,namespace,read
    from .cuphead_stage_audio_links import GROUP_CLASSES,follow_serialized_mixer_class,verified_mixer_group
    rows,source_digests=topology
    resolver=resources.resolver
    digests=dict(source_digests)
    source_assets=[]
    mixer_cache={}

    def checked_read(key,r):
        path=namespace(r,key[0])
        if path.name not in digests:
            digests[path.name]=file_sha(path)
        return read(key,r)

    def asset_record(link):
        name=None
        if link.target is not None:
            _,record=checked_read(link.target,resolver)
            candidate=record.get("m_Name")
            if type(candidate) is str:
                name=candidate
        return {"status":link.status,"identity":link.target,"name":name}

    for owner in rows:
        for item in owner["components"]:
            if item["kind"]!="AudioSource":
                continue
            key=(*item["scope"],"AudioSource")
            path,state=checked_read(key,resolver)
            clip=follow(path,state.get("m_audioClip"),"AudioClip",resolver)
            mixer=follow_serialized_mixer_class(path,state.get("OutputAudioMixerGroup"),GROUP_CLASSES,resolver)
            if clip.target is not None:
                checked_read(clip.target,resolver)
                container=namespace(resolver,clip.target[0])
                reader=resolver.readers[container][clip.target[1]]
                need(getattr(reader.type,"value",None)==83,"noise_asset_wrong_clip_class")
            if mixer not in mixer_cache:
                mixer_cache[mixer]=verified_mixer_group(mixer,resolver,checked_read)
            mixer=mixer_cache[mixer]
            source_assets.append({"slot":item["slot"],"clip":asset_record(clip),
                                  "mixer":asset_record(mixer)})
    need(bool(source_assets),"noise_leaf_unverified_audio")
    verify_sources(data,digests)
    return source_assets


def audio_asset_manifest(topology,assets):
    """Convert the verified original references to private, stable slot IDs."""
    from .cuphead_prefab_sprite_links import identity
    from .cuphead_stage_audio_links import GROUP_CLASSES
    rows,_=topology
    slots=[(o,c["slot"]) for o,row in enumerate(rows) for c in row["components"] if c["kind"]=="AudioSource"]
    need(bool(slots) and [slot for _,slot in slots]==[row["slot"] for row in assets],
         "noise_asset_unverified_source_slots")
    keys={}
    def entry(link,kinds):
        status,key=link.get("status"),link.get("identity")
        if status=="explicit_null" and key is None:
            return 0
        need(status in ("resolved_local","resolved_external") and
             isinstance(key,(tuple,list)) and len(key)==3 and key[2] in kinds,
             "noise_asset_unresolved_source")
        key=identity(key,key[2])
        return keys.setdefault(key,len(keys)+1)
    bound=[(owner,slot,entry(row["clip"],("AudioClip",)),entry(row["mixer"],GROUP_CLASSES))
           for (owner,slot),row in zip(slots,assets)]
    return {"sources":bound,"assets":tuple(keys)}


def verify_noise_clip_decodes(resources,data,manifest):
    """Private PCM16 decode proof for distinct clips, without exporting audio."""
    from .cuphead_audio_pcm import AudioPCMError
    from .cuphead_prefab_sprite_links import namespace
    from .cuphead_stage_audio_links import decode_source_clip
    r=resources.resolver
    clips={entry for entry in manifest["assets"] if entry[2]=="AudioClip"}
    decoded=0
    seen={}
    reasons={}
    approved={"original_audio_host_decoder_unavailable","unsupported_original_audio_resource_namespace",
              "unsupported_original_audio_resource_identity","unsupported_original_audio_payload",
              "unsupported_original_fsb_decoded_format","original_fsb_decode_refused",
              "invalid_original_pcm_frame_count","unsupported_original_audio_dimensions"}
    for key in sorted(clips):
        path=namespace(r,key[0])
        if path.name not in seen:
            seen[path.name]=file_sha(path)
        try:
            sample=decode_source_clip(key,r)
        except (ValueError,KeyError,TypeError,OSError) as exc:
            label=str(exc) if isinstance(exc,AudioPCMError) and str(exc) in approved else "unverified"
            reasons[label]=reasons.get(label,0)+1
        else:
            if sample.frames>0 and len(sample.data)==2*sample.channels*sample.frames:
                decoded+=1
            else:
                reasons["unverified"]=reasons.get("unverified",0)+1
    verify_sources(data,seen)
    return {"distinct":len(clips),"decoded":decoded,"unverified":len(clips)-decoded,"reasons":reasons}


def authored_leaf(resources,data,receipt,topology=None,audio=None):
    topology=source_topology(resources,data,receipt) if topology is None else topology
    rows,digests=topology
    target=tuple(receipt["component"])
    kinds=[]
    manager=None
    actor=None
    def is_enabled(scope):
        _,script=resources.reader(scope)
        enabled=script_header(script).get("m_Enabled")
        need(type(enabled) in (int,bool) and enabled in (0,1),"noise_leaf_unverified_behaviour")
        return int(enabled)

    for i,row in enumerate(rows):
        kind_row=[]
        for comp in row["components"]:
            kind=comp["kind"]
            if kind=="MonoBehaviour":
                if not i and comp["scope"]==target and actor is None:
                    actor=comp
                else:
                    need(i>0 and manager is None,"noise_leaf_unverified_component_inventory")
                    m=resolve(comp["scope"],one_ref(comp["node"],"/m_Script"),{"MonoScript"})[0]
                    tree=resources.read(m)
                    need(tree.get("m_AssemblyName") in ("Assembly-CSharp.dll","Assembly-CSharp") and
                         (tree.get("m_Namespace"),tree.get("m_ClassName"))==("",MANAGER_KIND),
                         "noise_leaf_unverified_component_inventory")
                    manager={"slot":comp["slot"],"enabled":is_enabled(comp["scope"])}
                    kind=MANAGER_KIND
            need(kind in KINDS,"noise_leaf_unverified_component_inventory")
            kind_row.append(kind)
        kinds.append(kind_row)
    need(actor is not None and "AudioSource" in kinds[0],"noise_leaf_unverified_component_inventory")
    enabled=is_enabled(target)
    if audio is None:
        audio=authored_audio(resources,data,topology)
    spatial=bind_spatial(resources,data,rows)["rows"]
    verify_sources(data,digests)
    return {"schema":"cuphead-boot-noise-tree-v2","spatial":spatial,"kinds":kinds,
            "enabled":enabled,"actor_slot":actor["slot"],"audio":audio,"manager":manager}


def topology_summary(topology):
    """Only enum IDs; never serialized object/path IDs, names, or values."""
    rows,_=topology
    return [[c["class_id"] for c in row["components"]] for row in rows]


# Public diagnostic categories are fixed by checked-in source, not a dump
# of arbitrary script names from the installation's MonoScript table.
NOISE_CHILD_SCRIPT_KINDS={"AudioManagerComponent":"group_manager","AudioWarble":"warble",
    "AudioIgnorePauseBehaviour":"ignore_pause","DeferredAudioSource":"deferred_source",
    "StartScreenAudio":"start_screen_audio","AudioNoiseHandler":"noise_handler",
    "AudioManager":"audio_manager","AudioManagerMixer":"audio_mixer"}


def child_script_categories(resources,topology):
    result=[]
    for owner in topology[0][1:]:
        for row in owner["components"]:
            if row["kind"]!="MonoBehaviour":
                continue
            scope=resolve(row["scope"],one_ref(row["node"],"/m_Script"),{"MonoScript"})[0]
            tree=resources.read(scope)
            kind="other"
            if tree.get("m_AssemblyName") in ("Assembly-CSharp","Assembly-CSharp.dll") and tree.get("m_Namespace")=="":
                kind=NOISE_CHILD_SCRIPT_KINDS.get(tree.get("m_ClassName"),"other_game_script")
            result.append(kind)
    return result


def verify_authored_audio(rows,compiler):
    from .cuphead_stage_audio_source_state import verify_arm11 as verify_scalars
    from .cuphead_stage_audio_curve_source import verify_arm11 as verify_curves
    from .cuphead_player_template_native import PlayerTemplateNativeError
    try:
        verify_scalars(tuple(tuple(row["scalars"]) for row in rows),compiler)
    except (ValueError,KeyError,TypeError,OSError,PlayerTemplateNativeError) as exc:
        raise ValueError("scalar_arm11_check_failed") from exc
    try:
        verify_curves({"rows":tuple((i,row["slot"],tuple(map(tuple,row["curves"])))
                                    for i,row in enumerate(rows))},compiler)
    except (ValueError,KeyError,TypeError,OSError,PlayerTemplateNativeError) as exc:
        raise ValueError("curves_arm11_check_failed") from exc


def native_audio_asset_plan(structure,manifest):
    from .cuphead_stage_audio_plan import ForestIndex,c_source,MAX_KEYS
    from .cuphead_stage_audio_links import GROUP_CLASSES
    from .cuphead_prefab_sprite_links import identity
    kinds=structure["kinds"]
    owners=tuple(range(len(kinds)))
    components=tuple((i,k) for i,group in enumerate(kinds) for k in group)
    expected=[(o,idx) for idx,(o,k) in enumerate(components) if k=="AudioSource"]
    audio=structure["audio"]
    source_rows=manifest["sources"]
    need(1<=len(owners)<=16 and 0<len(components)<=48 and
         [(r[0],r[1]) for r in source_rows]==expected and
         [a["slot"] for a in audio]==[idx for _,idx in expected],"noise_asset_unverified_source_slots")
    assets=tuple(identity(key,key[2]) for key in manifest["assets"])
    need(0<len(assets)<=96 and len(set(assets))==len(assets) and
         all(key[2]=="AudioClip" or key[2] in GROUP_CLASSES for key in assets),"noise_asset_unresolved_source")
    clips=tuple(key for key in assets if key[2]=="AudioClip")
    route=tuple(clips.index(key)+1 if key in clips else 0 for key in assets)
    rendered=[]
    for row,a in zip(source_rows,audio):
        owner,slot,clip,mixer=row
        need(type(clip) is int and type(mixer) is int and 0<=clip<=len(assets) and 0<=mixer<=len(assets) and
             (not clip or route[clip-1]) and (not mixer or not route[mixer-1]),"noise_asset_unresolved_source")
        scalars,curves=a["scalars"],a["curves"]
        need(len(scalars)==9 and len(curves)==4 and all(
            len(c)>=4 and type(c[0]) is int and 0<=c[0]<=MAX_KEYS and len(c)==4+4*c[0] for c in curves)
            and all(type(w) is int and 0<=w<=0xffffffff for w in (*scalars,*(w for c in curves for w in c))),
            "noise_leaf_wrong_curve_packet")
        rendered.append(((owner,slot,clip,mixer,scalars),tuple(w for c in curves for w in c)))
    return c_source((ForestIndex(owners,components,()),tuple(rendered),assets,route),
                    len(clips),"cup_boot_noise_audio_restore_plan").decode("ascii")


def native_plan(record,owner_size,transform_size,noise_size,manager_size=None):
    kinds,spatial,audio=(record[k] for k in ("kinds","spatial","audio"))
    need(record["schema"]=="cuphead-boot-noise-tree-v2" and 1<=len(kinds)==len(spatial)<=16,
         "noise_leaf_wrong_structure")
    def words(value):
        if isinstance(value,(list,tuple)):
            return "{"+",".join(words(v) for v in value)+"}"
        need(type(value) is int and 0<=value<=0xffffffff,"noise_leaf_bad_word")
        return f"0x{value:08x}u"
    need(all(type(n) is int and n>0 and n<=65536 and n%4==0 for n in (owner_size,transform_size,noise_size)),
         "noise_leaf_wrong_abi")
    manager=record.get("manager")
    need((manager is None and manager_size is None) or
         (isinstance(manager,dict) and type(manager_size) is int and 0<manager_size<=65536 and
          manager_size%4==0 and type(manager.get("enabled")) is int and manager["enabled"] in (0,1)),
         "noise_leaf_wrong_manager_abi")
    sizes={"Transform":(0x02fffffe,transform_size),"AudioSource":(0x02ffffef,36),
           "MonoBehaviour":(NOISE,noise_size),MANAGER_KIND:(MANAGER_TAG,manager_size)}
    owners,components,names,spans,transforms,audio_slots,actors,managers=[],[],[],[],[],[],[],[]
    for i,(row,inventory) in enumerate(zip(spatial,kinds)):
        parent=row["parent"]
        need((parent is None if i==0 else type(parent) is int and 0<=parent<i) and
             row["rect"] is False and inventory.count("Transform")==1 and
             row["transform_slot"]==inventory.index("Transform") and
             len(row["pose"])==3 and tuple(map(len,row["pose"]))==(3,4,3) and
             row["active"] in (0,1) and type(row["layer"]) is int and 0<=row["layer"]<=31 and
             all(kind in KINDS for kind in inventory) and (i!=0 or "AudioSource" in inventory) and
             (inventory.count("MonoBehaviour")==1 and MANAGER_KIND not in inventory
              if i==0 else "MonoBehaviour" not in inventory),
             "noise_leaf_wrong_structure")
        owners.append((owner_size,0xffffffff if parent is None else parent,row["active"],1,row["layer"],row["pose"]))
        transforms.append(len(components)+row["transform_slot"])
        for kind in inventory:
            if kind=="AudioSource":
                audio_slots.append(len(components))
            if kind=="MonoBehaviour":
                actors.append(len(components))
            if kind==MANAGER_KIND:
                managers.append(len(components))
            components.append((i,*sizes[kind]))
        name=row["name"].encode("utf-16-le","strict")
        need(len(name)<=4096,"noise_leaf_bad_name")
        spans.append((len(names),len(name)//2))
        names.extend(int.from_bytes(name[j:j+2],"little") for j in range(0,len(name),2))
    need(len(components)<=48 and actors==[record["actor_slot"]] and
         type(record["enabled"]) is int and record["enabled"] in (0,1) and
         [a["slot"] for a in audio]==audio_slots,"noise_leaf_wrong_state")
    need(managers==([] if manager is None else [manager.get("slot")]),"noise_leaf_wrong_manager_slot")
    behaviours=[(actors[0],NOISE,record["enabled"])]
    if managers:
        behaviours.append((managers[0],MANAGER_TAG,manager["enabled"]))
    packed=[]
    for a in audio:
        scalars,curves=a["scalars"],a["curves"]
        need(len(scalars)==9 and 0<=scalars[0]<=511 and len(curves)==len(CURVES) and all(
            len(c)>=4 and type(c[0]) is int and 0<=c[0]<=128 and len(c)==4+4*c[0] for c in curves),
            "noise_leaf_wrong_curve_packet")
        packed.append([word for curve in curves for word in curve])
    offsets=[0]
    for p in packed:
        offsets.append(offsets[-1]+len(p))
    return f'''
#include "cuphead_boot_noise.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#include "cuphead_prefab_materialize.h"
#include "cuphead_unity_audio_curves.h"
#include "cuphead_unity_audio_source_state.h"
static const uint16_t noise_names[]={words(names or [0])};
static const uint32_t noise_spans[][2]={words(spans)};
static const CupPrefabOwnerSpec noise_owners[]={words(owners)};
static const CupPrefabComponentSpec noise_components[]={words(components)};
static const CupAudioSourceAuthoredScalars noise_audio[]={words([a["scalars"] for a in audio])};
static const uint32_t noise_audio_slots[]={words(audio_slots)};
static const uint32_t noise_curves[]={words([w for p in packed for w in p])};
static const uint32_t noise_offsets[]={words(offsets)};
static const uint32_t noise_behaviour[][3]={words(behaviours)};
enum {{NOISE_OWNERS={len(owners)},NOISE_COMPONENTS={len(components)},NOISE_AUDIO_COUNT={len(audio)},
       NOISE_TR={transforms[0]},NOISE_ACTOR={actors[0]},NOISE_ENABLED={record["enabled"]}}};

int cup_boot_noise_materialize_structure(uint32_t generation,unsigned char **owner_out,uint32_t owner_count,
    unsigned char **component_out,uint32_t component_count,unsigned char **packet_out,uint32_t packet_count)
{{
    if (!owner_out || !component_out || !packet_out || owner_count!=NOISE_OWNERS ||
        component_count!=NOISE_COMPONENTS || packet_count!=NOISE_AUDIO_COUNT ||
        !generation || generation!=cup_rt_generation() || cup_u_audio_source_scalar_payload_bytes()!=36u)
        return 0;
    const unsigned char *names[NOISE_OWNERS];
    unsigned char *owners[NOISE_OWNERS],*components[NOISE_COMPONENTS],*packets[NOISE_AUDIO_COUNT];
    for (uint32_t i=0;i<NOISE_OWNERS;++i) {{
        names[i]=cup_rt_intern_string(noise_names+noise_spans[i][0],noise_spans[i][1]);
        if (!names[i]) return 0;
    }}
    if (!cup_u_materialize_scene_forest_with_names(generation,noise_owners,NOISE_OWNERS,noise_components,
            NOISE_COMPONENTS,1u,0,0,0,0,0,0,0,0,names,owners,components)) return 0;
    CupAuthoredBehaviour enabled[{len(behaviours)}];
    for (uint32_t i=0;i<{len(behaviours)}u;++i) {{
        enabled[i].component=components[noise_behaviour[i][0]];
        enabled[i].native_tag=noise_behaviour[i][1];
        enabled[i].enabled=noise_behaviour[i][2];
    }}
    if (!cup_u_publish_complete_world_pose(components[NOISE_TR],&noise_owners[0].local_pose) ||
        !cup_u_restore_authored_behaviour_batch(generation,enabled,{len(behaviours)}u)) return 0;
    for (uint32_t i=0;i<NOISE_AUDIO_COUNT;++i) {{
        unsigned char *audio=components[noise_audio_slots[i]];
        if (!cup_u_publish_audio_source_scalars(audio,&noise_audio[i]) ||
            !cup_u_materialize_audio_curve_packet(audio,noise_curves+noise_offsets[i],
                 noise_offsets[i+1u]-noise_offsets[i],&packets[i])) return 0;
    }}
    for (uint32_t i=0;i<NOISE_OWNERS;++i) owner_out[i]=owners[i];
    for (uint32_t i=0;i<NOISE_COMPONENTS;++i) component_out[i]=components[i];
    for (uint32_t i=0;i<NOISE_AUDIO_COUNT;++i) packet_out[i]=packets[i];
    return 1;
}}
'''


def verify_arm11(source,compiler,*,group_plan=False,source_storage=False):
    from .cuphead_player_template_native import run_private_arm11
    if group_plan:
        source+="\n#define VERIFY_NOISE_GROUP_PLAN 1\n"
    if source_storage:
        need(group_plan,"noise_leaf_wrong_structure")
        source+="\n#define VERIFY_NOISE_SOURCE_OBJECTS 1\n"
    run_private_arm11(source+r'''
#include "cuphead_unity_create.h"
#ifdef VERIFY_NOISE_GROUP_PLAN
static CupBootNoiseGroupBindings group_bindings,group_refused;
#endif
#ifdef VERIFY_NOISE_SOURCE_OBJECTS
static CupBootNoiseSourceObjects source_objects,source_refused;
static uint32_t noise_word(const unsigned char *p)
{
    return p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
#endif
static _Alignas(8) unsigned char arena[262144];
static unsigned char *owners[NOISE_OWNERS],*components[NOISE_COMPONENTS],*packets[NOISE_AUDIO_COUNT];

int main(void)
{
    uint32_t enabled=2;
    if (!cup_rt_bind_arena(arena,sizeof arena) ||
        !cup_boot_noise_materialize_structure(cup_rt_generation(),owners,NOISE_OWNERS,
             components,NOISE_COMPONENTS,packets,NOISE_AUDIO_COUNT) ||
        !cup_u_read_authored_behaviour_enabled(components[NOISE_ACTOR],&enabled) || enabled!=NOISE_ENABLED)
        return 1;
    for (uint32_t i=0;i<sizeof noise_behaviour/sizeof noise_behaviour[0];++i)
        if (!cup_rt_matches_payload(components[noise_behaviour[i][0]],noise_behaviour[i][1],
                 noise_components[noise_behaviour[i][0]].payload_bytes) ||
            !cup_u_read_authored_behaviour_enabled(components[noise_behaviour[i][0]],&enabled) ||
            enabled!=noise_behaviour[i][2]) return 1;
    for (uint32_t i=0;i<NOISE_COMPONENTS;++i) {
        unsigned char *owner=0;
        const CupPrefabOwnerSpec *spec=&noise_owners[noise_components[i].owner_index];
        if (!cup_u_read_component_gameobject(components[i],&owner) ||
            owner!=owners[noise_components[i].owner_index]) return 2;
        if (noise_components[i].exact_native_tag==CUP_NATIVE_TRANSFORM) {
            unsigned char *parent=0;
            unsigned char *expected=spec->parent_owner_index==UINT32_MAX ? 0 :
                cup_u_get_transform(owners[spec->parent_owner_index],CUP_NATIVE_TRANSFORM);
            CupTransformPoseWords pose;
            if (!cup_u_read_transform_parent(components[i],CUP_NATIVE_TRANSFORM,&parent) ||
                parent!=expected || !cup_u_read_verified_local_pose(components[i],&pose)) return 3;
            for (uint32_t k=0;k<3u;++k)
                if (pose.position[k]!=spec->local_pose.position[k] || pose.scale[k]!=spec->local_pose.scale[k])
                    return 4;
            for (uint32_t k=0;k<4u;++k)
                if (pose.rotation[k]!=spec->local_pose.rotation[k]) return 4;
        }
    }
    for (uint32_t i=0;i<NOISE_AUDIO_COUNT;++i) {
        CupAudioSourceAuthoredScalars audio;
        const CupAudioSourceAuthoredScalars *expected=&noise_audio[i];
        const unsigned char *source=components[noise_audio_slots[i]];
        if (!cup_u_read_audio_source_scalars(source,&audio) ||
            audio.flags!=expected->flags || audio.priority!=expected->priority ||
            audio.rolloff!=expected->rolloff || audio.volume!=expected->volume ||
            audio.pitch!=expected->pitch || audio.doppler!=expected->doppler ||
            audio.min_distance!=expected->min_distance || audio.max_distance!=expected->max_distance ||
            audio.pan_2d!=expected->pan_2d) return 5;
        for (uint32_t j=noise_offsets[i];j<noise_offsets[i+1u];++j) {
            uint32_t word;
            if (!cup_u_read_audio_curve_packet_word(source,packets[i],j-noise_offsets[i],&word) ||
                word!=noise_curves[j]) return 6;
        }
    }
#ifdef VERIFY_NOISE_GROUP_PLAN
    uint32_t gen=cup_rt_generation(),checkpoint=cup_rt_allocation_checkpoint();
    unsigned char *save=components[noise_audio_slots[0]];
    int checked_swap=0;
    for (uint32_t j=1;j<NOISE_AUDIO_COUNT;++j)
        if (noise_components[noise_audio_slots[0]].owner_index==noise_components[noise_audio_slots[j]].owner_index) {
            components[noise_audio_slots[0]]=components[noise_audio_slots[j]];
            components[noise_audio_slots[j]]=save;
            if (cup_boot_noise_bind_group_plan(gen,owners,NOISE_OWNERS,components,NOISE_COMPONENTS,&group_bindings) ||
                group_bindings.generation || group_bindings.plan) return 7;
            components[noise_audio_slots[j]]=components[noise_audio_slots[0]];
            components[noise_audio_slots[0]]=save;
            checked_swap=1;
            break;
        }
    if (!checked_swap ||
        !cup_boot_noise_bind_group_plan(gen,owners,NOISE_OWNERS,components,NOISE_COMPONENTS,&group_bindings) ||
        group_bindings.plan!=&noise_group_plan || group_bindings.generation!=gen ||
        cup_rt_typeof(group_bindings.manager)!=0x020003c9u ||
        cup_boot_noise_bind_group_plan(gen,owners,NOISE_OWNERS,components,NOISE_COMPONENTS,&group_bindings) ||
        checkpoint!=cup_rt_allocation_checkpoint()) return 8;
    for (uint32_t i=0;i<noise_group_plan.source_count;++i) {
        uint32_t slot=noise_group_sources[i].audio_slot;
        if (group_bindings.audio[i]!=(slot==UINT32_MAX ? 0 : components[slot])) return 9;
    }
    for (uint32_t i=0;i<noise_group_plan.group_count;++i) {
        uint32_t slot=noise_group_rows[i].emission_slot;
        if (group_bindings.emission[i]!=(slot==UINT32_MAX ? 0 : components[slot])) return 10;
    }
#ifdef VERIFY_NOISE_SOURCE_OBJECTS
    const CupBootNoiseSourceLayout *l=&noise_source_layout;
    CupBootNoiseSourceLayout invalid={l->bytes,l->audio,l->audio,l->was_just_played,l->is_faded_out,l->no_loop};
    if (cup_boot_noise_materialize_source_rows(&group_bindings,&invalid,&source_refused) ||
        source_refused.generation || checkpoint!=cup_rt_allocation_checkpoint() ||
        !cup_boot_noise_restore_source_rows(&group_bindings,&source_objects) ||
        source_objects.generation!=gen || source_objects.count!=group_bindings.plan->source_count ||
        cup_boot_noise_restore_source_rows(&group_bindings,&source_objects)) return 13;
    for (uint32_t i=0;i<source_objects.count;++i) {
        const unsigned char *obj=source_objects.rows[i];
        const CupBootNoiseSourceRow *r=&noise_group_sources[i];
        if (!cup_rt_matches_payload(obj,0x020003cbu,l->bytes) ||
            noise_word(obj+l->audio)!=(uint32_t)(uintptr_t)group_bindings.audio[i] ||
            noise_word(obj+l->original_volume)!=((r->authored_mask&1u)?r->original_volume:0) ||
            obj[l->was_just_played]!=((r->authored_mask&2u)?r->was_just_played:0) ||
            obj[l->is_faded_out]!=((r->authored_mask&4u)?r->is_faded_out:0) ||
            obj[l->no_loop]!=r->no_loop) return 14;
        for (uint32_t j=0;j<i;++j)
            if (source_objects.rows[j]==obj) return 15;
    }
#endif
    if (!cup_u_finalize_destroy(group_bindings.manager) ||
        cup_boot_noise_bind_group_plan(gen,owners,NOISE_OWNERS,components,NOISE_COMPONENTS,&group_refused) ||
        group_refused.plan || group_refused.manager || group_refused.generation) return 11;
#ifdef VERIFY_NOISE_SOURCE_OBJECTS
    if (cup_boot_noise_restore_source_rows(&group_bindings,&source_refused) || source_refused.generation)
        return 16;
#endif
    if (!cup_rt_bind_arena(arena,sizeof arena) ||
        cup_boot_noise_bind_group_plan(gen,owners,NOISE_OWNERS,components,NOISE_COMPONENTS,&group_refused) ||
        group_refused.plan || group_refused.manager || group_refused.generation) return 12;
#endif
    return 0;
}
''',compiler,extra_sources=("cuphead_prefab_materialize.c","cuphead_prefab_reference_boot.c",
            "cuphead_managed_string.c","cuphead_unity_audio_source_state.c","cuphead_unity_audio_curves.c")+
            (("cuphead_boot_noise_group_source.c",) if source_storage else ()))
