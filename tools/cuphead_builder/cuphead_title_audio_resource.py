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


def resolve_component(resources,source,pointer):
    # Non-generic Load and Instantiate return Object. The original isinst
    # succeeds only when that Object is a component, not its owner GameObject.
    # Do not assume type conversion or extract a component from an owner.
    with phase("resource_not_component"):
        component=resources.follow(source,pointer,"MonoBehaviour")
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


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("installation",type=Path)
    p.add_argument("methods",type=Path)
    p.add_argument("--private-output",type=Path)
    args=p.parse_args()
    try:
        with redirect_stdout(io.StringIO()),redirect_stderr(io.StringIO()):
            results=read_plan(args.installation,args.methods)
            if args.private_output:
                with phase("private_output"):
                    exclusive_write(args.private_output,json.dumps(results).encode("utf-8"))
    except TitleAudioSourceError as exc:
        print(f"Original title audio resource: phase={exc}; activation=false")
        return 1
    print(f"Original title audio resource: component_bound=true owners={len(results['owners'])} "
          f"components={sum(results['kinds'].values())} audio_sources={results['kinds'].get('AudioSource',0)} "
          f"audio_state={results['audio_state']} activation=false")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
