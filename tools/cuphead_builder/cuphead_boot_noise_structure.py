"""Materialize the exact original AudioNoiseHandler leaf and authored audio state."""
from pathlib import Path

from .cuphead_boot_noise_source import NOISE
from .cuphead_boot_prefab_spatial import bind_spatial
from .cuphead_original_boot_scene import file_sha
from .cuphead_stage_audio_curve_source import CURVES,curve_words
from .cuphead_stage_audio_source_state import LINKS,reference_status,scalar_words
from .cuphead_stage_graph import script_header
from .cuphead_startup_prefab_source import COMPONENT,need,numbered,one_ref,prefab_node,resolve

KINDS=("Transform","AudioSource","MonoBehaviour")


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


def authored_leaf(resources,data,receipt):
    r=resources.resolver
    owner,target=tuple(receipt["owner"]),tuple(receipt["component"])
    node=prefab_node(r,owner)
    comps=[resolve(owner,edge) for edge in numbered(node,COMPONENT)]
    need(node["status"]=="decoded" and len(comps)==len(KINDS) and
         {kind for _,kind in comps}==set(KINDS) and (target,"MonoBehaviour") in comps,
         "noise_leaf_unverified_component_inventory")
    by_kind={kind:scope for scope,kind in comps}
    scopes={key[0] for key in (owner,*(loc for loc,_ in comps))}
    need(all(scope==Path(scope).name and (data/scope).is_file() and
             not (data/scope).is_symlink() for scope in scopes),"noise_leaf_unverified_source")
    digests={scope:file_sha(data/scope) for scope in scopes}
    for scope,kind in comps:
        component=prefab_node(r,scope)
        need(component["type"]==kind and
             resolve(scope,one_ref(component,"/m_GameObject"),{"GameObject"})[0]==owner,
             "noise_leaf_unverified_component_owner")
    transform=resources.read(by_kind["Transform"])
    father=transform.get("m_Father")
    need(transform.get("m_Children")==[] and isinstance(father,dict) and
         all(type(father.get(k)) is int and father[k]==0 for k in ("m_FileID","m_PathID")),
         "noise_leaf_unverified_root_transform")
    spatial=bind_spatial(resources,data,[{"scope":owner,"parent":None,"components":
                       [{"scope":scope,"kind":kind} for scope,kind in comps]}])["rows"][0]
    _,script=resources.reader(target)
    enabled=script_header(script).get("m_Enabled")
    need(type(enabled) in (int,bool) and enabled in (0,1),"noise_leaf_unverified_behaviour")
    audio_scope=by_kind["AudioSource"]
    audio=resources.read(audio_scope)
    audio_node=prefab_node(r,audio_scope)
    need(audio_node["status"]=="decoded","noise_leaf_unverified_audio")
    scalars=scalar_words(audio)
    curves=tuple(curve_words(audio.get(kind)) for kind in CURVES)
    # The external resources still require their own verified runtime bindings.
    # Retain exact source identity, never attach a guessed clip or mixer.
    links={}
    for key,field,kind in LINKS:
        pointer=one_ref(audio_node,field)
        links[key]={"status":reference_status(pointer,kind),"pointer":pointer}
    need(all(file_sha(data/scope)==digest for scope,digest in digests.items()),"noise_leaf_source_changed")
    return {"schema":"cuphead-boot-noise-leaf-v1","spatial":spatial,"kinds":[kind for _,kind in comps],
            "enabled":int(enabled),"scalars":scalars,"curves":curves,"links":links}


def native_plan(record,owner_size,transform_size,noise_size):
    kinds=record["kinds"]
    spatial=record["spatial"]
    need(record["schema"]=="cuphead-boot-noise-leaf-v1" and len(kinds)==3 and set(kinds)==set(KINDS) and
         spatial["parent"] is None and spatial["rect"] is False and spatial["transform_slot"]==kinds.index("Transform")
         and len(spatial["pose"])==3 and tuple(map(len,spatial["pose"]))==(3,4,3) and
         spatial["active"] in (0,1) and type(spatial["layer"]) is int and 0<=spatial["layer"]<=31,
         "noise_leaf_wrong_structure")
    need(all(type(n) is int and n>0 and n<=65536 and n%4==0 for n in (owner_size,transform_size,noise_size)),
         "noise_leaf_wrong_abi")
    need(type(record["enabled"]) is int and record["enabled"] in (0,1) and
         isinstance(record["scalars"],(list,tuple)) and len(record["scalars"])==9 and
         0<=record["scalars"][0]<=511,"noise_leaf_wrong_state")
    curves=record["curves"]
    need(isinstance(curves,(list,tuple)) and len(curves)==len(CURVES) and all(
        len(c)>=4 and type(c[0]) is int and 0<=c[0]<=128 and len(c)==4+4*c[0] for c in curves),
        "noise_leaf_wrong_curve_packet")
    def words(value):
        if isinstance(value,(list,tuple)):
            return "{"+",".join(words(v) for v in value)+"}"
        need(type(value) is int and 0<=value<=0xffffffff,"noise_leaf_bad_word")
        return f"0x{value:08x}u"
    name=spatial["name"].encode("utf-16-le","strict")
    need(len(name)<=4096,"noise_leaf_bad_name")
    units=[int.from_bytes(name[i:i+2],"little") for i in range(0,len(name),2)]
    sizes={"Transform":(0x02fffffe,transform_size),"AudioSource":(0x02ffffef,36),"MonoBehaviour":(NOISE,noise_size)}
    return f'''
#include "cuphead_boot_noise.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#include "cuphead_prefab_materialize.h"
#include "cuphead_unity_audio_curves.h"
#include "cuphead_unity_audio_source_state.h"

static const uint16_t noise_name[]={words(units or [0])};
static const CupPrefabOwnerSpec noise_owner={words((owner_size,0xffffffff,spatial["active"],1,spatial["layer"],spatial["pose"]))};
static const CupPrefabComponentSpec noise_components[]={words([(0,*sizes[k]) for k in kinds])};
static const CupAudioSourceAuthoredScalars noise_audio={words(record["scalars"])};
static const uint32_t noise_curves[]={words([word for curve in curves for word in curve])};
enum {{NOISE_TR={kinds.index("Transform")},NOISE_AUDIO={kinds.index("AudioSource")},
       NOISE_ACTOR={kinds.index("MonoBehaviour")},NOISE_ENABLED={record["enabled"]}}};

int cup_boot_noise_materialize_structure(uint32_t generation,
    unsigned char **handles,unsigned char **audio_curve_packet)
{{
    if (!handles || !audio_curve_packet || !generation || generation!=cup_rt_generation() ||
        noise_components[NOISE_AUDIO].payload_bytes!=cup_u_audio_source_scalar_payload_bytes())
        return 0;
    const unsigned char *name=cup_rt_intern_string(noise_name,{len(units)}u);
    unsigned char *owner[1],*components[3],*packet=0;
    if (!name || !cup_u_materialize_scene_forest_with_names(generation,&noise_owner,1u,noise_components,
            3u,1u,0,0,0,0,0,0,0,0,&name,owner,components))
        return 0;
    const CupAuthoredBehaviour enabled={{components[NOISE_ACTOR],0x020003ceu,NOISE_ENABLED}};
    if (!cup_u_publish_complete_world_pose(components[NOISE_TR],&noise_owner.local_pose) ||
        !cup_u_publish_audio_source_scalars(components[NOISE_AUDIO],&noise_audio) ||
        !cup_u_restore_authored_behaviour_batch(generation,&enabled,1u) ||
        !cup_u_materialize_audio_curve_packet(components[NOISE_AUDIO],noise_curves,
             sizeof noise_curves/sizeof noise_curves[0],&packet))
        return 0;
    for (uint32_t i=0;i<3u;++i) handles[i]=components[i];
    *audio_curve_packet=packet;
    return 1;
}}
'''


def verify_arm11(source,compiler):
    from .cuphead_player_template_native import run_private_arm11
    run_private_arm11(source+r'''
#include "cuphead_unity_create.h"
static _Alignas(8) unsigned char arena[65536];
static unsigned char *components[3];

int main(void)
{
    unsigned char *packet=0,*owner=0,*parent=0;
    const unsigned char *name=0;
    CupAudioSourceAuthoredScalars audio;
    CupTransformPoseWords pose;
    uint32_t enabled=2;
    if (!cup_rt_bind_arena(arena,sizeof arena) ||
        !cup_boot_noise_materialize_structure(cup_rt_generation(),components,&packet) ||
        !cup_u_read_component_gameobject(components[NOISE_ACTOR],&owner) ||
        !cup_u_read_named_gameobject(owner,&name) || !name ||
        !cup_u_read_transform_parent(components[NOISE_TR],CUP_NATIVE_TRANSFORM,&parent) || parent ||
        !cup_u_read_complete_world_pose(components[NOISE_TR],&pose) ||
        !cup_u_read_audio_source_scalars(components[NOISE_AUDIO],&audio) ||
        !cup_u_read_authored_behaviour_enabled(components[NOISE_ACTOR],&enabled) || enabled!=NOISE_ENABLED)
        return 1;
    for (uint32_t i=0;i<3u;++i)
        if (pose.position[i]!=noise_owner.local_pose.position[i] || pose.scale[i]!=noise_owner.local_pose.scale[i])
            return 2;
    for (uint32_t i=0;i<4u;++i)
        if (pose.rotation[i]!=noise_owner.local_pose.rotation[i]) return 3;
    if (audio.flags!=noise_audio.flags || audio.priority!=noise_audio.priority || audio.rolloff!=noise_audio.rolloff ||
        audio.volume!=noise_audio.volume || audio.pitch!=noise_audio.pitch || audio.doppler!=noise_audio.doppler ||
        audio.min_distance!=noise_audio.min_distance || audio.max_distance!=noise_audio.max_distance ||
        audio.pan_2d!=noise_audio.pan_2d) return 4;
    for (uint32_t i=0;i<sizeof noise_curves/sizeof noise_curves[0];++i) {
        uint32_t word;
        if (!cup_u_read_audio_curve_packet_word(components[NOISE_AUDIO],packet,i,&word) || word!=noise_curves[i])
            return 5;
    }
    return 0;
}
''',compiler,extra_sources=("cuphead_prefab_materialize.c","cuphead_prefab_reference_boot.c",
            "cuphead_managed_string.c","cuphead_unity_audio_source_state.c","cuphead_unity_audio_curves.c"))
