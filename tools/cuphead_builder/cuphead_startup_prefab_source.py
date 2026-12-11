"""Bind Cuphead.Init's original resource calls to the real bootstrap prefab."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re

from .cuphead_arm11_aot import class_token_at, read_methods
from .cuphead_collision_layout import Metadata, blob, table_name, type_name
from .cuphead_dialoguer_resource import Resources, lookup_resource, resource_phase
from .cuphead_original_boot_scene import file_sha
from .cuphead_stage_index import data_directory
from .cuphead_transform_list_proof import GAME, at, exact_body

INIT=0x06000d92
OWNER=0x020003ed
DIGEST="6cee413cd4047fd443967f23b436b8990638cd20fa63b4a370472b56bfbc38cb"
COMPONENT=re.compile(r"/m_Component/([0-9]+)/component")
CHILD=re.compile(r"/m_Children/([0-9]+)")


class StartupPrefabError(ValueError):
    pass


def need(ok,label):
    if not ok:
        raise StartupPrefabError(label)


def resource_receipt():
    return {"method":INIT,"owner":OWNER,"load":0x2b000070,"clone":0x2b000071,
            "load_site":0x8c87d,"clone_site":0x8c882}


def verify_init_calls(record):
    code=record["instructions"]
    need(tuple(record.get(k) for k in ("assembly","declaring_type_token","name","signature_hex",
                                       "is_static","exception_handlers"))==
         (GAME,"0x020003ed","Init","00010102",True,[]) and
         sha256(bytes.fromhex("".join(i["bytes"] for i in code))).hexdigest()==DIGEST,
         "startup_prefab_cuphead_init_changed")
    for n,offset,rid in ((5,0x8c87d,0x70),(6,0x8c882,0x71)):
        i=code[n]
        operand=i.get("operand") or {}
        need((i["offset"],i["opcode"],operand.get("kind"),operand.get("table"),operand.get("rid"))==
             (offset,"call","metadata_token","MethodSpec",rid),"startup_prefab_wrong_callsite")


def bound_resource(md,methods):
    pe=md.game
    t=pe.net.mdtables
    verify_init_calls(methods[INIT])
    code,_=exact_body(pe,methods,OWNER&0xffffff,INIT&0xffffff,"Init","00010102",
                      edges={5:0x2b000070,6:0x2b000071})
    need(type_name(at(t,"TypeDef",OWNER&0xffffff))=="Cuphead" and
         sha256(b"".join(i.get_bytes() for i in code)).hexdigest()==DIGEST,
         "startup_prefab_cuphead_init_changed")
    literal=getattr(code[4].operand,"value",0)
    need(code[4].offset==0x8c878 and code[4].opcode.name=="ldstr" and literal>>24==0x70,
         "startup_prefab_resource_literal_unverified")
    key=pe.net.user_strings.get(literal&0xffffff)
    need(isinstance(getattr(key,"value",None),str) and key.value and
         key.value==methods[INIT]["instructions"][4]["operand"]["value"] and
         all(0x20<=ord(c)<0x7f for c in key.value) and len(key.value)<=240,
         "startup_prefab_resource_key_unverified")
    bound_types=[]
    for rid,cla,name,signature in ((0x70,"UnityEngine.Resources","Load","1001011e000e"),
                                   (0x71,"UnityEngine.Object","Instantiate","1001011e001e00")):
        spec=at(t,"MethodSpec",rid)
        inst=blob(spec.Instantiation)
        need(inst[:3]==b"\x0a\x01\x12" and table_name(spec.Method)=="MemberRef",
             "startup_prefab_generic_method_unverified")
        token,end=class_token_at(inst,3,allow_external=True)
        need(token.startswith("0x01") and end==len(inst),"startup_prefab_wrong_generic_type")
        ref=at(t,"TypeRef",int(token,16)&0xffffff)
        _,linked,scope=md.resolve_ref(t,ref)
        need(scope=="UnityEngine.CoreModule" and type_name(linked)=="UnityEngine.GameObject",
             "startup_prefab_generic_type_not_gameobject")
        member=spec.Method.row
        need(table_name(member.Class)=="TypeRef" and type_name(member.Class.row)==cla and
             str(member.Name)==name and blob(member.Signature).hex()==signature,
             "startup_prefab_wrong_core_overload")
        _,linked_owner,module=md.resolve_ref(t,member.Class.row)
        need(module=="UnityEngine.CoreModule" and type_name(linked_owner)==cla and
             sum(str(m.row.Name)==name and blob(m.row.Signature).hex()==signature and
                 m.row.Flags.mdStatic for m in linked_owner.MethodList)==1,
             "startup_prefab_unlinked_core_method")
        bound_types.append(linked)
    need(bound_types[0] is bound_types[1],"startup_prefab_load_clone_types_disagree")
    return key.value


def numbered(node,pattern):
    matches=[]
    for ref in node["references"]:
        m=pattern.fullmatch(ref["field"])
        if m:
            matches.append((int(m.group(1)),ref))
    matches.sort(key=lambda item:item[0])
    need([n for n,_ in matches]==list(range(len(matches))),"startup_prefab_object_slots_unverified")
    return [ref for _,ref in matches]


def one_ref(node,name):
    matches=[r for r in node["references"] if r["field"]==name]
    need(len(matches)==1,"startup_prefab_required_edge_unverified")
    return matches[0]


def resolve(node,ref,expected=None):
    status=ref.get("status")
    kind=ref.get("target_type")
    source=node[0] if status=="resolved_local" else ref.get("target_file")
    pid=ref.get("path_id")
    need(status in {"resolved_local","resolved_external"} and isinstance(source,str)
         and source and type(pid) is int and pid and isinstance(kind,str)
         and (expected is None or kind in expected),"startup_prefab_wrong_scoped_target")
    return (source,pid),kind


def graph(resources,root):
    r=resources.resolver
    stack=[(root,None,None)]
    owners,seen_owners,seen_components=[],set(),set()
    scripts=[]
    transforms={"Transform","RectTransform"}
    while stack:
        owner,expected_transform,parent=stack.pop()
        need(owner not in seen_owners and len(seen_owners)<1024,"startup_prefab_bounded_hierarchy")
        seen_owners.add(owner)
        node=r.load_node(*owner)
        need(node["type"]=="GameObject" and node["status"]=="decoded","startup_prefab_wrong_gameobject")
        components=[]
        all_poses=[]
        owner_index=len(owners)
        for edge in numbered(node,COMPONENT):
            pointer,kind=resolve(owner,edge)
            need(pointer not in seen_components and len(seen_components)<4096,
                 "startup_prefab_duplicate_or_excess_component")
            seen_components.add(pointer)
            candidate=r.load_node(*pointer)
            need(candidate["type"]==kind and
                 resolve(pointer,one_ref(candidate,"/m_GameObject"),{"GameObject"})[0]==owner,
                 "startup_prefab_component_has_wrong_owner")
            row={"scope":pointer,"kind":kind,"status":candidate["status"]}
            if kind in transforms:
                all_poses.append((pointer,candidate))
            elif kind=="MonoBehaviour":
                script=resolve(pointer,one_ref(candidate,"/m_Script"),{"MonoScript"})[0]
                authored=resources.read(script)
                ident=tuple(authored.get(k) for k in ("m_AssemblyName","m_Namespace","m_ClassName"))
                need(all(type(x) is str for x in ident) and ident[0] and ident[2],
                     "startup_prefab_unverified_monobehaviour")
                row["script"]=ident
                scripts.append((owner_index,ident))
            components.append(row)
        need(len(all_poses)==1,"startup_prefab_missing_or_duplicate_transform")
        transform,pose=all_poses[0]
        need(expected_transform is None or transform==expected_transform,
             "startup_prefab_wrong_child_transform")
        father=one_ref(pose,"/m_Father")
        if parent is None:
            need(father["status"]=="null","startup_prefab_resource_is_not_root")
            parent_index=None
        else:
            parent_transform,parent_index=parent
            need(resolve(transform,father,transforms)[0]==parent_transform,"startup_prefab_wrong_parent_transform")
        owners.append({"scope":owner,"parent":parent_index,"components":components})
        children=[]
        for child_ref in numbered(pose,CHILD):
            child=resolve(transform,child_ref,transforms)[0]
            child_pose=r.load_node(*child)
            target=resolve(child,one_ref(child_pose,"/m_GameObject"),{"GameObject"})[0]
            children.append((target,child,(transform,owner_index)))
        stack.extend(reversed(children))
    core=[i for i,(asm,ns,name) in scripts if asm in (GAME,"Assembly-CSharp") and ns=="" and name=="Cuphead"]
    need(core==[0],"startup_prefab_cuphead_component_not_unique_at_root")
    return owners


def plan(installation,methods_path):
    data=data_directory(installation)
    assembly=data/"Managed"/GAME
    need(assembly.is_file() and not assembly.is_symlink(),"startup_prefab_original_assembly_missing")
    md=Metadata(assembly)
    try:
        key=bound_resource(md,read_methods(methods_path,GAME))
    finally:
        md.close()
    import UnityPy
    with resource_phase("startup_prefab_resource_ingest_unverified"):
        resources=Resources(data,UnityPy.load)
        source,pointer=lookup_resource(resources.manager_trees(),key)
        root=resources.follow(source,pointer,"GameObject")
        owners=graph(resources,root)
    return {"schema":"cuphead-startup-prefab-source-v1","original_assembly_sha256":file_sha(assembly),
            "root_source_sha256":file_sha(data/root[0]),"owners":owners,"resource_key":key,
            "covers_serialized_component_values":False,"covers_awake_execution":False}


def main(argv=None):
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("installation",type=Path)
    cli.add_argument("methods",type=Path)
    cli.add_argument("--private-output",type=Path)
    args=cli.parse_args(argv)
    try:
        proof=plan(args.installation,args.methods)
        if args.private_output:
            with os.fdopen(os.open(args.private_output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"w",
                           encoding="utf-8") as stream:
                json.dump(proof,stream,indent=2)
                stream.write("\n")
        owners=proof["owners"]
        print("Original startup prefab:",f"owners={len(owners)} "
              f"components={sum(len(o['components']) for o in owners)} awake_verified=false")
    except (ValueError,OSError,KeyError,TypeError):
        print("Original startup prefab: exact resource or structural hierarchy unverified; awake_verified=false")
        return 1
    return 0


if __name__=="__main__":
    raise SystemExit(main())
