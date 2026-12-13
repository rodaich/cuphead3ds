"""Resolve the authored object loaded by the original StartScreen.Start."""
from argparse import ArgumentParser
from collections import Counter
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path

from .cuphead_arm11_aot import read_methods
from .cuphead_boot_engine_member import exact_linked_member
from .cuphead_boot_noise_structure import authored_audio, authored_audio_assets, source_topology, verify_sources
from .cuphead_boot_prefab_spatial import bind_spatial
from .cuphead_collision_layout import (CilMethodBody, Metadata, _DnfileMethodBodyReader, blob,
                                       table_name, type_name)
from .cuphead_dialoguer_resource import Resources
from .cuphead_levels_private_data import exclusive_write
from .cuphead_original_boot_scene import file_sha
from .cuphead_stage_index import data_directory
from .cuphead_stage_managed_storage import ASSET_LOADER_GAME_SHA
from .cuphead_startup_prefab_source import (lookup_boot_resource, one_ref, prefab_node, resolve)
from .cuphead_transform_list_proof import GAME, at, exact_body

START=0x06003a39
OWNER=0x020009b2
AUDIO=0x020009b5
EDGES={9:0x06003a45,11:0x0a000003,13:0x7003b67c,14:0x0a000612,15:0x0a000613,
       16:AUDIO,19:0x7003b944,20:0x0a00042b}
BRANCHES={1:3,6:9,12:21}


class TitleAudioSourceError(ValueError):
    pass


def need(ok,label):
    if not ok:
        raise TitleAudioSourceError(label)


@contextmanager
def phase(label):
    try:
        yield
    except TitleAudioSourceError:
        raise
    except (ValueError,TypeError,KeyError,IndexError,AttributeError,OSError,RuntimeError) as exc:
        if str(exc)=="startup_prefab_resource_missing":
            label="key_missing"
        elif str(exc)=="startup_prefab_resource_duplicate":
            label="key_ambiguous"
        raise TitleAudioSourceError(label) from None


def verify_start_archive(row):
    need(tuple(row.get(k) for k in ("assembly","type","declaring_type_token","name","signature_hex",
                                   "is_static","is_virtual","local_signature_hex","exception_handlers"))==
         (GAME,"StartScreen",f"0x{OWNER:08x}","Start","200001",False,False,"070112a6d4",[]) and
         sha256(bytes.fromhex("".join(x["bytes"] for x in row["instructions"]))).hexdigest()==
         "7f967b3a65b08c87bc316b1354a44c15197bda4f5e5ed7368e7bf8abf6fd3a10","original_start_body")
    code=row["instructions"]
    key,name=(code[i]["operand"]["value"] for i in (13,19))
    need(type(key) is str and key.isascii() and 0<len(key)<=240 and
         all(0x20<=ord(c)<0x7f for c in key) and
         type(name) is str and 0<len(name.encode("utf-16-le"))<=480,"original_start_literals")
    return key,name


def prove_managed(md,methods):
    key,name=verify_start_archive(methods[START])
    need(sha256(bytes(md.game.__data__)).hexdigest()==ASSET_LOADER_GAME_SHA,"original_image")
    t=md.game.net.mdtables
    body,_=exact_body(md.game,methods,OWNER&0xffffff,START&0xffffff,"Start","200001",
                      edges=EDGES,branches=BRANCHES)
    raw_method=at(t,"MethodDef",START&0xffffff)
    need(not raw_method.Flags.mdVirtual and not raw_method.Flags.mdStatic and
         raw_method.ImplFlags.miManaged and raw_method.ImplFlags.miIL and
         type_name(at(t,"TypeDef",AUDIO&0xffffff))=="StartScreenAudio","original_start_flags")
    for i,literal in ((13,key),(19,name)):
        need(getattr(md.game.net.user_strings.get(EDGES[i]&0xffffff),"value",None)==literal,
             "original_start_literals")
    for tok,typename,method,caller_sig,core_sig,rid,digest in (
        (0xa000612,"UnityEngine.Resources","Load","00011282050e","000112830c0e",0xc6f,
         "5cbc2e823b31e33c417c75f3118019470decec4df9a9f279cbafaad31ff30d17"),
        (0xa000613,"UnityEngine.Object","Instantiate","0001128205128205","000112830c12830c",0xfa4,
         "ae3c1a4dd7e14bc219fb60627a55b30df6d992005346225c39cd0bfda04e84e6"),
    ):
        ref=at(t,"MemberRef",tok&0xffffff)
        need(str(ref.Name)==method and table_name(ref.Class)=="TypeRef" and type_name(ref.Class.row)==typename and
             blob(ref.Signature).hex()==caller_sig,"original_start_resource_overload")
        tables,typ,module=md.resolve_ref(t,ref.Class.row)
        actual=at(tables,"MethodDef",rid)
        engine=md.load(md.directory/"UnityEngine.CoreModule.dll")
        source=CilMethodBody(_DnfileMethodBodyReader(engine,actual))
        need(module=="UnityEngine.CoreModule" and str(actual.Name)==method and actual.Flags.mdStatic and
             actual.ImplFlags.miManaged and actual.ImplFlags.miIL and not source.exception_handlers and
             blob(actual.Signature).hex()==core_sig and sum(e.row is actual for e in typ.MethodList)==1 and
             sha256(b"".join(i.get_bytes() for i in source.instructions)).hexdigest()==digest,
             "original_start_resource_overload")
    need(exact_linked_member(md,t,EDGES[20],"UnityEngine.Object","set_name","2001010e",False),
         "original_start_rename")
    need(body[16].opcode.name=="isinst","original_start_expected_component")
    return key,name


# Fixed public phases only; do not reflect file names, GUIDs, path IDs or
# arbitrary Unity type labels from original files in CI.
RESOURCE_EXTERNAL_PHASES={
    "unsupported_external_path":"resource_external_path_unsupported",
    "unverified_external_guid_or_type":"resource_external_identity_unverified",
    "ambiguous_external_file":"resource_external_file_ambiguous",
    "missing_external_file":"resource_external_file_missing",
    "unsafe_external_file":"resource_external_file_refused",
    "unverified_serialized_file":"resource_external_file_unverified",
    "missing_external_path_id":"resource_external_target_missing",
}
RESOURCE_PHASES={
    "invalid_pointer":"resource_pointer_invalid",
    "invalid_file_id":"resource_file_index_invalid",
    "null":"resource_pointer_null",
    "unresolved_local":"resource_local_target_missing",
}


def resolve_component(resources,source,pointer):
    # Static PPtr class is not evidence of a live Unity Resources.Load result.
    # Surface its type/scope without ever reinterpreting an owner GameObject as
    # the component expected by the original non-generic Instantiate + isinst.
    with phase("resource_pointer_invalid"):
        ref=resources.resolve_pointer(source,pointer)
        status=ref["status"]
        if status not in ("resolved_local","resolved_external"):
            failure=RESOURCE_PHASES.get(status,"resource_pointer_unverified")
            if status=="unresolved_external":
                failure=RESOURCE_EXTERNAL_PHASES.get(ref.get("reason"),"resource_external_unresolved")
            raise TitleAudioSourceError(failure)
        kind=ref.get("target_type")
        need(kind!="GameObject","resource_serialized_game_object")
        need(kind=="MonoBehaviour","resource_serialized_other_type")
        component=(ref.get("target_file",source[0]),ref["path_id"])
    with phase("component_lineage"):
        n=prefab_node(resources.resolver,component)
        need(n["type"]=="MonoBehaviour","component_lineage")
        root=resolve(component,one_ref(n,"/m_GameObject"),{"GameObject"})[0]
        script=resolve(component,one_ref(n,"/m_Script"),{"MonoScript"})[0]
        script_tree=resources.read(script)
        need((script_tree.get("m_Namespace"),script_tree.get("m_ClassName"))==("","StartScreenAudio") and
             script_tree.get("m_AssemblyName") in (GAME,"Assembly-CSharp"),"component_script")
    return component,root,script


def read_plan(installation,methods_path):
    import UnityPy
    with phase("installation"):
        data=data_directory(installation)
        game=data/"Managed"/GAME
        need(game.is_file() and not game.is_symlink(),"installation")
    with phase("managed_resource_route"):
        md=Metadata(game)
        try:
            key,name=prove_managed(md,read_methods(methods_path,GAME))
        finally:
            md.close()
    with phase("resource_index"):
        resources=Resources(data,UnityPy.load)
        manager_digests={p.name:file_sha(p) for p in resources.manager_paths}
        source,pointer=lookup_boot_resource(resources.manager_trees(),key)
    component,root,script=resolve_component(resources,source,pointer)
    with phase("prefab_hierarchy"):
        script_name=script[0]
        need(Path(script_name).name==script_name and (data/script_name).is_file() and
             not (data/script_name).is_symlink(),"component_lineage")
        topology=source_topology(resources,data,{"owner":root,"component":component})
        owners,digests=topology
        all_digests={**manager_digests,**digests,script_name:file_sha(data/script_name)}
        slots=[c["slot"] for c in owners[0]["components"] if c["scope"]==component]
        need(len(slots)==1,"component_lineage")
        spatial=bind_spatial(resources,data,owners)["rows"]
        verify_sources(data,all_digests)
    counts=Counter(c["kind"] for o in owners for c in o["components"])
    nodes=[{"scope":o["scope"],"parent":o["parent"],
            "components":[{k:c[k] for k in ("scope","kind","slot","class_id")}
                          for c in o["components"]]} for o in owners]
    result={"schema":"cuphead-title-audio-resource-v1","assembly_sha256":ASSET_LOADER_GAME_SHA,
            "sources":all_digests,"key":key,"original_clone_name":name,"loaded_component":component,
            "prefab_root":root,"target_type":AUDIO,"receiver":slots[0],"script":script,
            "owners":nodes,"spatial":spatial,"kinds":dict(counts)}
    # AudioSource state is a separate claim: a valid original hierarchy is
    # still usable when payload linkage or mixer processing is not yet ready.
    result["audio_state"]="no_sources"
    if counts["AudioSource"]:
        try:
            with phase("audio_scalar_source"):
                result["audio_sources"]=authored_audio(resources,data,topology)
            with phase("audio_link_source"):
                result["audio_assets"]=authored_audio_assets(resources,data,topology)
            result["audio_state"]="verified_authored"
        except TitleAudioSourceError as exc:
            result["audio_state"]=str(exc)
    return result


def emit_resource_branch(record):
    need(record.get("schema")=="cuphead-title-audio-resource-v1" and
         record.get("assembly_sha256")==ASSET_LOADER_GAME_SHA and record.get("target_type")==AUDIO,
         "native_plan")
    kinds=record["kinds"]
    count=sum(kinds.values())
    receiver=record["receiver"]
    need(kinds.get("MonoBehaviour")==1 and 0<count<=48 and type(receiver) is int and
         0<=receiver<count,"native_lifecycle_inventory")
    need(record["spatial"] and record["spatial"][0]["active"]==1,"native_inactive_prefab")
    need(kinds.get("AudioSource",0)==0 or record["audio_state"]=="verified_authored",
         "native_audio_state_unverified")

    def units(text):
        need(type(text) is str and text,"native_plan")
        b=text.encode("utf-16-le")
        need(len(b)<=480,"native_plan")
        return ",".join(str(int.from_bytes(b[i:i+2],"little")) for i in range(0,len(b),2))

    from .cuphead_prefab_binding import ENGINE_TAGS
    tags={"MonoBehaviour":AUDIO,**ENGINE_TAGS}
    layout=[item for row in record["owners"] for item in row["components"]]
    need(len(layout)==count and [x["slot"] for x in layout]==list(range(count)) and
         Counter(x["kind"] for x in layout)==kinds and layout[receiver]["kind"]=="MonoBehaviour" and
         all(row["kind"] in tags for row in layout),"native_component_layout")
    return _NATIVE.replace("@KEY@",units(record["key"])).replace(
        "@NAME@",units(record["original_clone_name"])).replace(
        "@COUNT@",str(count)).replace("@TARGET@",str(receiver)).replace(
        "@TAGS@",",".join(f"0x{tags[x['kind']]:08x}u" for x in layout))


_NATIVE=r"""
#include "cuphead_title_audio_clone.h"
#include "cuphead_unity_name_internal.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"

#define AUDIO 0x020009b5u
#define TITLE 0x020009b2u

static int same_world(uint32_t g,uint32_t epoch,uint32_t revision)
{
    return g==cup_rt_generation() && epoch==cup_u_scene_membership_world_epoch(g) &&
        revision==cup_u_scene_membership_world_revision(g);
}

int cup_aot_title_start_audio(CupTitleAudioStart *s,const CupTitleAwake *title,
                              const CupTitleAudioCloneServices *api)
{
    static const uint16_t literal[]={@KEY@},new_name[]={@NAME@};
    static const uint32_t tags[]={@TAGS@};
    const uint32_t g=cup_rt_generation(),epoch=cup_u_scene_membership_world_epoch(g);
    const uint32_t rev=cup_u_scene_membership_world_revision(g);
    unsigned char *title_owner=0,*known=0;
    if (!s || s->owner || !title || title->owner!=title || !title->finished ||
        !epoch || title->epoch!=epoch || title->generation!=g ||
        !cup_u_read_component_gameobject(title->receiver,&title_owner) ||
        !cup_u_scene_contains_live(g,title->receiver,TITLE,cup_u_get_transform(title_owner,CUP_NATIVE_TRANSFORM)) ||
        !cup_aot_title_audio_read_current(&known)) return 0;
    s->owner=s; s->finished=0;
    /* The original call uses Unity Object equality, not CLR null. */
    if (!cup_u_equal(known,0)) { s->finished=1; return 1; }
    if (!api || !api->load || !api->instantiate) return 0;

    unsigned char *key=cup_rt_intern_string(literal,sizeof literal/sizeof *literal);
    unsigned char *name=cup_rt_intern_string(new_name,sizeof new_name/sizeof *new_name);
    unsigned char *source=0,*source_owner=0;
    if (!key || !name || api->load(api->context,key,&source)!=1 || !same_world(g,epoch,rev) ||
        !cup_u_is_registered_component(source,AUDIO) || !cup_u_read_component_gameobject(source,&source_owner) ||
        cup_u_scene_contains_live(g,source,AUDIO,cup_u_get_transform(source_owner,CUP_NATIVE_TRANSFORM))) return 0;
    const uint32_t checkpoint=cup_rt_allocation_checkpoint();
    CupTitleAudioClone clone;
    clone.count=0;
    clone.root_transform=0;
    for (uint32_t i=0;i<CUP_TITLE_AUDIO_MAX_COMPONENTS;++i) {
        clone.rows[i].component=0; clone.rows[i].transform=0; clone.rows[i].excluded_by_dontsave=0;
    }
    if (api->instantiate(api->context,source,&clone)!=1 || !same_world(g,epoch,rev) ||
        clone.count!=@COUNT@u || !clone.root_transform) return 0;
    unsigned char *root_owner=0,*target_owner=0;
    uint32_t active=0;
    unsigned char *target=clone.rows[@TARGET@u].component;
    if (!cup_rt_payload_allocated_after(target,AUDIO,g,checkpoint) ||
        !cup_u_read_component_gameobject(clone.root_transform,&root_owner) ||
        !cup_u_read_component_gameobject(target,&target_owner) || target_owner!=root_owner ||
        clone.rows[@TARGET@u].transform!=clone.root_transform || root_owner==source_owner ||
        !cup_u_read_transform_owner_active_in_hierarchy(clone.root_transform,CUP_NATIVE_TRANSFORM,&active) ||
        active!=1u) return 0;
    for (uint32_t i=0;i<clone.count;++i) {
        unsigned char *component=clone.rows[i].component,*owner=0;
        const uint32_t tag=cup_rt_typeof(component);
        if (tag!=tags[i] || !cup_rt_payload_allocated_after(component,tag,g,checkpoint) ||
            !cup_u_read_component_gameobject(component,&owner) ||
            !cup_rt_payload_allocated_after(owner,CUP_NATIVE_GAMEOBJECT,g,checkpoint)) return 0;
    }
    if (!cup_u_scene_membership_admit(g,clone.root_transform,clone.rows,clone.count) ||
        !cup_aot_title_audio_awake(target) || g!=cup_rt_generation() ||
        epoch!=cup_u_scene_membership_world_epoch(g) ||
        !cup_u_scene_membership_is_persistent(g,root_owner) ||
        !cup_aot_title_audio_read_current(&known) || known!=target ||
        !cup_u_commit_boot_gameobject_name(root_owner,name)) return 0;
    s->finished=1;
    return 1;
}
"""


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("installation",type=Path)
    p.add_argument("methods",type=Path)
    p.add_argument("--private-output",type=Path)
    p.add_argument("--private-native-output",type=Path)
    args=p.parse_args()
    try:
        with redirect_stdout(io.StringIO()),redirect_stderr(io.StringIO()):
            results=read_plan(args.installation,args.methods)
            if args.private_output:
                with phase("private_output"):
                    exclusive_write(args.private_output,json.dumps(results).encode("utf-8"))
            if args.private_native_output:
                try:
                    exclusive_write(args.private_native_output,emit_resource_branch(results).encode("ascii"))
                    result_native="compiled_input"
                except (TitleAudioSourceError,OSError,ValueError,TypeError,KeyError):
                    result_native="not_emitted"
            else:
                result_native="not_requested"
    except TitleAudioSourceError as exc:
        print(f"Original title audio resource: phase={exc}; activation=false")
        return 1
    print(f"Original title audio resource: component_bound=true owners={len(results['owners'])} "
          f"components={sum(results['kinds'].values())} audio_sources={results['kinds'].get('AudioSource',0)} "
          f"audio_state={results['audio_state']} native={result_native} activation=false")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
