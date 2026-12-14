"""Bind Cuphead.Init's original resource calls to the real bootstrap prefab."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re

from .cuphead_arm11_aot import Unsupported, class_token_at, read_methods
from .cuphead_boot_engine_member import exact_linked_member
from .cuphead_collision_layout import Metadata, blob, table_name, type_name, CilMethodBody, _DnfileMethodBodyReader
from .cuphead_dialoguer_resource import Resources, container_rows
from .cuphead_original_boot_scene import file_sha
from .cuphead_stage_index import data_directory
from .cuphead_transform_list_proof import GAME, at, exact_body, exact_method

INIT=0x06000d92
OWNER=0x020003ed
DIGEST="6cee413cd4047fd443967f23b436b8990638cd20fa63b4a370472b56bfbc38cb"
CLOSED_CUPHEAD_SIG="0a01128fb4"
COMPONENT=re.compile(r"/m_Component/([0-9]+)/component")
CHILD=re.compile(r"/m_Children/([0-9]+)")
GET_OWNER,SET_ACTIVE=0x0a00015c,0x0a00015d
ACTIVATIONS={0x8c8be:(0x02000c59,0x8c8c4),0x8c8d3:(0x02000441,0x8c8d9),
             0x8c8e8:(0x02000c0d,0x8c8ee)}
ACTIVATION_FIELDS=(
    (0x170c,"rewired",0x02000c59,0x8c8b9),
    (0x170e,"eventSystem",0x02000441,0x8c8ce),
    (0x170d,"controlMapper",0x02000c0d,0x8c8e3),
)
ACTIVATE_MEMBERS=((GET_OWNER,"UnityEngine.Component","get_gameObject","20001249"),
                  (SET_ACTIVE,"UnityEngine.GameObject","SetActive","20010102"))


class StartupPrefabError(ValueError):
    pass


def need(ok,label):
    if not ok:
        raise StartupPrefabError(label)


def resource_receipt():
    return {"method":INIT,"owner":OWNER,"load":0x2b000070,"clone":0x2b000071,
            "load_site":0x8c87d,"clone_site":0x8c882,"closed_type":OWNER}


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
        if "instantiation_hex" in operand:
            need(operand["instantiation_hex"]==CLOSED_CUPHEAD_SIG,
                 "startup_prefab_wrong_generic_type")
    by_offset={i["offset"]:i for i in code}
    for rid,name,_,site in ACTIVATION_FIELDS:
        field=by_offset[site]
        op=field.get("operand") or {}
        need(field["opcode"]=="ldfld" and tuple(op.get(k) for k in ("kind","table","rid","symbol"))==
             ("metadata_token","Field",rid,"Cuphead::"+name),"startup_prefab_unverified_activation_field")
    for address,(_,setter) in ACTIVATIONS.items():
        for site,(token,cla,name,sig) in zip((address,setter),ACTIVATE_MEMBERS):
            i=by_offset[site]
            op=i.get("operand") or {}
            need(i["opcode"]=="callvirt" and tuple(op.get(k) for k in
                 ("kind","table","rid","symbol","signature_hex","scope_assembly","scope_public_key_token"))==
                ("metadata_token","MemberRef",token&0xffffff,cla+"::"+name,sig,"UnityEngine.CoreModule",""),
                 "startup_prefab_unverified_activation_call")


def bound_resource(md,methods=None):
    pe=md.game
    t=pe.net.mdtables
    activation={site:GET_OWNER for site in ACTIVATIONS}
    activation.update({setter:SET_ACTIVE for _,setter in ACTIVATIONS.values()})
    raw_method=exact_method(t,OWNER&0xffffff,INIT&0xffffff,"Init","00010102")
    need(raw_method.Flags.mdStatic and not raw_method.Flags.mdAbstract and raw_method.ImplFlags.miIL and
         raw_method.ImplFlags.miManaged and raw_method.Rva,"startup_prefab_wrong_init_flags")
    il=CilMethodBody(_DnfileMethodBodyReader(pe,raw_method))
    code=il.instructions
    edges={0x8c87d:0x2b000070,0x8c882:0x2b000071,**activation,
           **{site:0x04000000|rid for rid,_,_,site in ACTIVATION_FIELDS}}
    need(not il.exception_handlers and len(code)>6 and
         {i.offset:getattr(i.operand,"value",0) for i in code if i.offset in edges}==edges,
         "startup_prefab_wrong_raw_initializer")
    if methods is not None:
        verify_init_calls(methods[INIT])
        raw_edges={i:edges[row["offset"]] for i,row in enumerate(methods[INIT]["instructions"])
                   if row["offset"] in edges}
        exact_body(pe,methods,OWNER&0xffffff,INIT&0xffffff,"Init","00010102",edges=raw_edges)
    for token,cla,name,sig in ACTIVATE_MEMBERS:
        with startup_phase("managed_owner_method" if token==GET_OWNER else "managed_activation_method"):
            need(exact_linked_member(md,t,token,cla,name,sig,False),
                 "startup_prefab_unlinked_activation_overload")
    need(type_name(at(t,"TypeDef",OWNER&0xffffff))=="Cuphead" and
         sha256(b"".join(i.get_bytes() for i in code)).hexdigest()==DIGEST,
         "startup_prefab_cuphead_init_changed")
    literal=getattr(code[4].operand,"value",0)
    need(code[4].offset==0x8c878 and code[4].opcode.name=="ldstr" and literal>>24==0x70,
         "startup_prefab_resource_literal_unverified")
    key=pe.net.user_strings.get(literal&0xffffff)
    need(isinstance(getattr(key,"value",None),str) and key.value and
         (methods is None or key.value==methods[INIT]["instructions"][4]["operand"]["value"]) and
         all(0x20<=ord(c)<0x7f for c in key.value) and len(key.value)<=240,
         "startup_prefab_resource_key_unverified")
    local=at(t,"TypeDef",OWNER&0xffffff)
    # Resolve the closed generic argument in the game image. Both calls use
    # Cuphead, a Component; its owning GameObject is not the generic result.
    bound_types=[]
    for rid,cla,name,signature in ((0x70,"UnityEngine.Resources","Load","1001011e000e"),
                                   (0x71,"UnityEngine.Object","Instantiate","1001011e001e00")):
        spec=at(t,"MethodSpec",rid)
        inst=blob(spec.Instantiation)
        need(inst[:3]==b"\x0a\x01\x12" and table_name(spec.Method)=="MemberRef",
             "startup_prefab_generic_method_unverified")
        linked=closed_resource_type(t,inst)
        need(linked is local,"startup_prefab_wrong_generic_type")
        member=spec.Method.row
        need(table_name(member.Class)=="TypeRef" and type_name(member.Class.row)==cla and
             str(member.Name)==name and blob(member.Signature).hex()==signature,
             "startup_prefab_wrong_core_overload")
        with startup_phase("managed_generic_method_scope"):
            _,linked_owner,module=md.resolve_ref(t,member.Class.row)
        need(module=="UnityEngine.CoreModule" and type_name(linked_owner)==cla and
             sum(str(m.row.Name)==name and blob(m.row.Signature).hex()==signature and
                 m.row.Flags.mdStatic for m in linked_owner.MethodList)==1,
             "startup_prefab_unlinked_core_method")
        bound_types.append(linked)
    need(bound_types[0] is bound_types[1],"startup_prefab_load_clone_types_disagree")
    return key.value


def closed_resource_type(t,inst):
    need(inst[:3]==b"\x0a\x01\x12","startup_prefab_generic_method_unverified")
    token,end=class_token_at(inst,3,allow_external=True)
    need(token==f"0x{OWNER:08x}" and end==len(inst) and inst.hex()==CLOSED_CUPHEAD_SIG,
         "startup_prefab_wrong_generic_type")
    target=at(t,"TypeDef",OWNER&0xffffff)
    need(type_name(target)=="Cuphead" and not target.Flags.tdInterface and not target.Flags.tdAbstract,
         "startup_prefab_wrong_generic_type")
    return target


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


def prefab_node(resolver,location):
    node=resolver.load_node(*location)
    # The closure walker streams these references to honor its edge budget.
    # The prefab binder examines the same node several times; snapshot only
    # here so validating m_GameObject cannot consume m_Father and m_Children.
    return {**node,"references":tuple(node["references"])}


def graph(resources,root,*,root_script="Cuphead"):
    from .cuphead_boot_prefab_ui_state import capture_links
    r=resources.resolver
    stack=[(root,None,None)]
    owners,seen_owners,seen_components=[],set(),set()
    scripts=[]
    transforms={"Transform","RectTransform"}
    while stack:
        owner,expected_transform,parent=stack.pop()
        need(owner not in seen_owners and len(seen_owners)<1024,"startup_prefab_bounded_hierarchy")
        seen_owners.add(owner)
        with startup_phase("prefab_owner_decode"):
            node=prefab_node(r,owner)
        need(node["type"]=="GameObject" and node["status"]=="decoded","startup_prefab_wrong_gameobject")
        components=[]
        all_poses=[]
        owner_index=len(owners)
        for edge in numbered(node,COMPONENT):
            pointer,kind=resolve(owner,edge)
            need(pointer not in seen_components and len(seen_components)<4096,
                 "startup_prefab_duplicate_or_excess_component")
            seen_components.add(pointer)
            with startup_phase("prefab_component_decode"):
                candidate=prefab_node(r,pointer)
            need(candidate["type"]==kind and
                 resolve(pointer,one_ref(candidate,"/m_GameObject"),{"GameObject"})[0]==owner,
                 "startup_prefab_component_has_wrong_owner")
            row={"scope":pointer,"kind":kind,"status":candidate["status"]}
            if kind in transforms:
                all_poses.append((pointer,candidate))
            elif kind=="MonoBehaviour":
                script=resolve(pointer,one_ref(candidate,"/m_Script"),{"MonoScript"})[0]
                with startup_phase("prefab_script_decode"):
                    authored=resources.read(script)
                ident=tuple(authored.get(k) for k in ("m_AssemblyName","m_Namespace","m_ClassName"))
                need(all(type(x) is str for x in ident) and ident[0] and ident[2],
                     "startup_prefab_unverified_monobehaviour")
                row["script"]=ident
                ui_pointers=capture_links(row,candidate["references"])
                if ui_pointers:
                    row["strict_ui_pointers"]=ui_pointers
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
            with startup_phase("prefab_child_decode"):
                child_pose=prefab_node(r,child)
            target=resolve(child,one_ref(child_pose,"/m_GameObject"),{"GameObject"})[0]
            children.append((target,child,(transform,owner_index)))
        stack.extend(reversed(children))
    core=[i for i,(asm,ns,name) in scripts if asm in (GAME,"Assembly-CSharp") and ns=="" and name==root_script]
    need(core==[0],"startup_prefab_cuphead_component_not_unique_at_root")
    return owners


def lookup_boot_resource(managers,key):
    # Resources.Load treats its path as case-insensitive. This one managed
    # key has verified printable ASCII units; case-fold only ASCII and do
    # not strip an extension, substitute path separators or guess a basename.
    # Reject even case-only alias collisions so there is no winner by order.
    need(isinstance(key,str) and key.isascii() and key and
         all(0x20<=ord(c)<0x7f for c in key) and len(key)<=240,
         "startup_prefab_resource_key_unverified")
    match=None
    wanted=key.lower()
    for source,tree in managers:
        need(isinstance(tree,dict),"startup_prefab_resource_manager_shape")
        with startup_phase("resource_table_shape"):
            for name,pointer in container_rows(tree.get("m_Container")):
                if name.isascii() and name.lower()==wanted:
                    need(match is None,"startup_prefab_resource_duplicate")
                    match=(source,pointer)
    need(match is not None,"startup_prefab_resource_missing")
    return match


def resource_prefab(resources,source,pointer):
    # A Resources entry may point at the prefab root or at the component.
    # In both cases authenticate the unique original Cuphead on the root.
    target_component=None
    with startup_phase("prefab_resource_target"):
        try:
            root=resources.follow(source,pointer,"GameObject")
        except ValueError:
            target_component=resources.follow(source,pointer,"MonoBehaviour")
            node=prefab_node(resources.resolver,target_component)
            root=resolve(target_component,one_ref(node,"/m_GameObject"),{"GameObject"})[0]
    owners=graph(resources,root)
    main,=(tuple(c["scope"]) for c in owners[0]["components"]
           if c.get("script") in ((GAME,"","Cuphead"),("Assembly-CSharp","","Cuphead")))
    need(target_component is None or target_component==main,"startup_prefab_wrong_resource_component")
    return root,owners,main


def activation_field_identities(md):
    tables=md.game.net.mdtables
    cuphead=at(tables,"TypeDef",OWNER&0xffffff)
    result={}
    for rid,name,tag,_ in ACTIVATION_FIELDS:
        field=at(tables,"Field",rid)
        sig=blob(field.Signature)
        need(str(field.Name)==name and not field.Flags.fdStatic and not field.Flags.fdNotSerialized and
             any(r.row is field for r in cuphead.FieldList) and sig[:2]==b"\x06\x12",
             "startup_prefab_activation_field_unverified")
        token,end=class_token_at(sig,2)
        need(token==f"0x{tag:08x}" and end==len(sig),"startup_prefab_activation_field_unverified")
        authored=at(tables,"TypeDef",tag&0xffffff)
        result[name]=(str(authored.TypeNamespace or ""),str(authored.TypeName),tag)
    return result


def activation_links(resources,owners,identities):
    root_script,=(row for row in owners[0]["components"]
                  if row.get("script") in ((GAME,"","Cuphead"),("Assembly-CSharp","","Cuphead")))
    source=tuple(root_script["scope"])
    node=prefab_node(resources.resolver,source)
    need(node["status"] in ("decoded","script_generated"),"startup_prefab_activation_source_unverified")
    # The clone must resolve to actual remapped component slots, never to
    # file/path IDs interpreted as arena pointers or assets outside the tree.
    slots={tuple(c["scope"]):(owner_index,slot,c)
           for owner_index,owner in enumerate(owners) for slot,c in enumerate(owner["components"])}
    bindings=[]
    for name,(namespace,script,tag) in identities.items():
        pointer,_=resolve(source,one_ref(node,"/"+name),{"MonoBehaviour"})
        match=slots.get(pointer)
        need(match is not None,"startup_prefab_activation_target_outside_tree")
        owner_index,slot,item=match
        need(tuple(item.get("script") or ()) in ((GAME,namespace,script),("Assembly-CSharp",namespace,script)),
             "startup_prefab_activation_target_wrong_script")
        bindings.append({"field":name,"type_tag":tag,"owner":owner_index,"component":slot})
    return bindings


SAFE_PHASES={"managed_binding","managed_owner_method","managed_activation_method","managed_generic_type_scope",
             "managed_generic_method_scope","resource_index","resource_root","resource_table_shape","prefab_hierarchy",
             "prefab_resource_target","prefab_owner_decode","prefab_component_decode","prefab_script_decode",
             "prefab_child_decode"}
RAW_FAILURES={
    "startup_prefab_wrong_init_flags":"managed_init_flags",
    "startup_prefab_wrong_raw_initializer":"managed_init_edges",
    "startup_prefab_cuphead_init_changed":"managed_init_body",
    "startup_prefab_resource_literal_unverified":"managed_key_instruction",
    "startup_prefab_resource_key_unverified":"managed_key_encoding",
    "startup_prefab_generic_method_unverified":"managed_methodspec_encoding",
    "startup_prefab_wrong_generic_type":"managed_methodspec_argument",

    "startup_prefab_wrong_core_overload":"managed_methodspec_memberref",
    "startup_prefab_unlinked_core_method":"managed_methodspec_target",
    "startup_prefab_load_clone_types_disagree":"managed_methodspec_identity",
    "startup_prefab_resource_manager_shape":"resource_manager_shape",
    "startup_prefab_resource_missing":"resource_key_missing",
    "startup_prefab_resource_duplicate":"resource_key_ambiguous",
    "startup_prefab_bounded_hierarchy":"prefab_non_tree_or_capacity",
    "startup_prefab_wrong_gameobject":"prefab_owner_type",
    "startup_prefab_required_edge_unverified":"prefab_edge_missing_or_repeated",
    "startup_prefab_wrong_scoped_target":"prefab_edge_target",
    "startup_prefab_duplicate_or_excess_component":"prefab_component_reuse_or_capacity",
    "startup_prefab_component_has_wrong_owner":"prefab_component_owner",
    "startup_prefab_unverified_monobehaviour":"prefab_script_identity",
    "startup_prefab_missing_or_duplicate_transform":"prefab_owner_transform",
    "startup_prefab_wrong_child_transform":"prefab_child_transform",
    "startup_prefab_resource_is_not_root":"prefab_root_transform",
    "startup_prefab_wrong_parent_transform":"prefab_parent_transform",
    "startup_prefab_cuphead_component_not_unique_at_root":"prefab_cuphead_identity",
    "startup_prefab_wrong_resource_component":"prefab_resource_component",
    "startup_prefab_object_slots_unverified":"prefab_slot_order",
}


@contextmanager
def startup_phase(label):
    try:
        yield
    except StartupPrefabError as exc:
        # Preserve only module-owned fixed labels, never engine error text.
        if str(exc) in SAFE_PHASES or str(exc) in RAW_FAILURES:
            raise
        raise StartupPrefabError(label) from None
    except Exception:
        raise StartupPrefabError(label) from None


def plan(installation,methods_path=None):
    data=data_directory(installation)
    assembly=data/"Managed"/GAME
    need(assembly.is_file() and not assembly.is_symlink(),"startup_prefab_original_assembly_missing")
    with startup_phase("managed_binding"):
        md=Metadata(assembly)
        try:
            key=bound_resource(md,read_methods(methods_path,GAME) if methods_path is not None else None)
            try:
                identities=activation_field_identities(md)
            except (ValueError,KeyError,Unsupported):
                identities=None
        finally:
            md.close()
    import UnityPy
    with startup_phase("resource_index"):
        resources=Resources(data,UnityPy.load)
    with startup_phase("resource_root"):
        source,pointer=lookup_boot_resource(resources.manager_trees(),key)
    resources.resolver.private_scalars={}
    resources.resolver.private_rgba={}
    with startup_phase("prefab_hierarchy"):
        root,owners,source_component=resource_prefab(resources,source,pointer)
    from .cuphead_boot_prefab_ui_state import capture
    strict_ui_scalars=capture(owners,resources.resolver.private_scalars,resources.resolver.private_rgba)
    resources.resolver.private_scalars=None
    resources.resolver.private_rgba=None
    from .cuphead_boot_noise_source import source_noise_prefab
    noise=None
    try:
        noise=source_noise_prefab(resources,source_component)
    except (ValueError,KeyError,TypeError):
        pass
    noise_structure_status="source_unverified"
    if noise is not None:
        from .cuphead_boot_noise_structure import (audio_asset_manifest,authored_audio,authored_audio_assets,
                                                   authored_leaf,child_script_categories,inventory_summary,
                                                   source_topology,topology_summary,verify_noise_clip_decodes)
        try:
            noise["inventory"]=inventory_summary(resources,noise,owners)
        except (ValueError,KeyError,TypeError,OSError):
            pass
        try:
            topology=source_topology(resources,data,noise)
            noise["topology_summary"]=topology_summary(topology)
            try:
                noise["child_script_categories"]=child_script_categories(resources,topology)
            except (ValueError,KeyError,TypeError,OSError):
                pass
            try:
                noise["audio_proof"]=authored_audio(resources,data,topology)
            except (ValueError,KeyError,TypeError,OSError) as exc:
                allowed_audio={"noise_leaf_unverified_audio","noise_leaf_source_changed","audio_curve_wrong_layout",
                               "audio_curve_wrong_key_layout","audio_source_bad_i32",
                               "startup_prefab_required_edge_unverified"}
                noise["audio_status"]=str(exc) if str(exc) in allowed_audio else "unverified"
            try:
                noise["audio_assets"]=authored_audio_assets(resources,data,topology)
                noise["audio_manifest"]=audio_asset_manifest(topology,noise["audio_assets"])
                noise["clip_decodes"]=verify_noise_clip_decodes(resources,data,noise["audio_manifest"])
            except (ValueError,KeyError,TypeError,OSError):
                pass
            noise["leaf"]=authored_leaf(resources,data,noise,topology,noise.get("audio_proof"))
            if noise["leaf"].get("manager") is not None:
                from .cuphead_boot_noise_manager import capture_manager
                try:
                    noise["manager_authored"]=capture_manager(resources,data,topology,noise["leaf"])
                except (ValueError,KeyError,TypeError,OSError) as exc:
                    allowed_manager={"boot_noise_manager_wrong_list","boot_noise_manager_wrong_enum",
                        "boot_noise_manager_wrong_source_shape","boot_noise_manager_wrong_group_shape",
                        "boot_noise_manager_wrong_key","boot_noise_manager_wrong_payload",
                        "boot_noise_manager_wrong_component","boot_noise_manager_wrong_source_reference",
                        "dialoguer_script_schema_byte_extent_unverified"}
                    noise["manager_status"]=str(exc) if str(exc) in allowed_manager else "unverified"

        except (ValueError,KeyError,TypeError,OSError) as exc:
            allowed={"noise_leaf_unverified_component_inventory","noise_leaf_unverified_source","noise_leaf_unverified_component_owner",
                     "noise_leaf_unverified_root_transform","noise_leaf_unverified_behaviour","noise_leaf_unverified_audio",
                     "noise_leaf_source_changed","audio_curve_wrong_layout","audio_curve_wrong_key_layout",
                     "audio_source_bad_i32","startup_prefab_required_edge_unverified"}
            noise_structure_status=str(exc) if str(exc) in allowed else "authored_fields_unverified"
        else:
            noise_structure_status="captured"
    from .cuphead_boot_prefab_spatial import bind_spatial,canvas_authored,canvas_view_authored
    spatial=None
    try:
        spatial=bind_spatial(resources,data,owners)
    except (ValueError,KeyError,TypeError,OSError):
        pass
    canvas=canvas_view=None
    if spatial:
        try:
            canvas=canvas_authored(resources,owners)
            need(all(file_sha(data/f)==digest for f,digest in spatial["sources"].items()),
                 "boot_prefab_spatial_source_changed")
        except (ValueError,KeyError,TypeError,OSError,OverflowError):
            canvas=None
        try:
            canvas_view=canvas_view_authored(resources,owners)
            need(all(file_sha(data/f)==digest for f,digest in spatial["sources"].items()),
                 "boot_prefab_spatial_source_changed")
        except (ValueError,KeyError,TypeError,OSError,OverflowError):
            canvas_view=None
    if spatial is None:
        for owner in owners:
            for row in owner["components"]:
                row.pop("strict_ui_pointers",None)
    enabled=None
    enabled_status="spatial_unverified"
    if spatial:
        from .cuphead_boot_prefab_behaviours import source_enabled
        try:
            enabled=source_enabled(owners,resources,data)
        except (ValueError,KeyError,TypeError,OSError) as exc:
            allowed={"boot_behaviour_source_capacity","boot_behaviour_source_path","boot_behaviour_source_type",
                     "boot_behaviour_enabled_unverified","boot_behaviour_source_changed"}
            enabled_status=str(exc) if str(exc) in allowed else "header_unverified"
        else:
            enabled_status="verified"
    links=None
    if identities is not None:
        try:
            links=activation_links(resources,owners,identities)
        except (ValueError,KeyError,TypeError):
            pass
    return {"schema":"cuphead-startup-prefab-source-v1","original_assembly_sha256":file_sha(assembly),
            "root_source_sha256":file_sha(data/root[0]),"owners":owners,"resource_key":key,
            "resource_component":source_component,"closed_resource_type":OWNER,
            "activation_links":links,"noise_prefab":noise,"noise_structure_status":noise_structure_status,"spatial":spatial,"canvas":canvas,"canvas_view":canvas_view,
            "authored_behaviour_enabled":enabled,"authored_behaviour_status":enabled_status,
            "strict_ui_scalars":strict_ui_scalars if spatial is not None else None,"covers_serialized_component_values":False,"covers_awake_execution":False}


def main(argv=None):
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("installation",type=Path)
    cli.add_argument("methods",type=Path,nargs="?")
    cli.add_argument("--private-output",type=Path)
    cli.add_argument("--private-spatial-source",type=Path)
    args=cli.parse_args(argv)
    try:
        proof=plan(args.installation,args.methods)
        if args.private_output:
            with os.fdopen(os.open(args.private_output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"w",
                           encoding="utf-8") as stream:
                json.dump(proof,stream,indent=2)
                stream.write("\n")
        if args.private_spatial_source and proof["spatial"] is not None:
            from .cuphead_boot_prefab_spatial import emit_spatial,emit_canvas,emit_canvas_view
            from .cuphead_levels_private_data import exclusive_write
            spatial_c=emit_spatial(proof["spatial"]["rows"])
            if proof["canvas"] is not None:
                spatial_c+=emit_canvas(proof["canvas"])
            if proof["canvas_view"] is not None:
                spatial_c+=emit_canvas_view(proof["canvas_view"])
            exclusive_write(args.private_spatial_source,spatial_c)
        view=proof["canvas_view"]
        if view is not None:
            print("Original startup prefab Canvas view:",
                  f"canvases={len(view)} camera_links={sum(r[1]!=0xffffffff for r in view)} execution=false")
        else:
            print("Original startup prefab Canvas view: authored state unverified; execution=false")
        canvas=proof["canvas"]
        if canvas is not None:
            print("Original startup prefab canvas:",f"renderers={len(canvas['renderers'])} "
                  f"groups={len(canvas['groups'])} execution=false")
        else:
            print("Original startup prefab canvas: authored state unverified; execution=false")
        owners=proof["owners"]
        print("Original startup prefab:",f"owners={len(owners)} "
              f"components={sum(len(o['components']) for o in owners)} "
              f"activation_links={len(proof['activation_links'] or ())} "
              f"spatial_owners={len(proof['spatial']['rows']) if proof['spatial'] else 0} "
              f"noise_source={'verified' if proof['noise_prefab'] else 'unverified'} awake_verified=false")
    except (ValueError,OSError,KeyError,TypeError,Unsupported) as exc:
        label=str(exc) if isinstance(exc,StartupPrefabError) else ""
        stage=RAW_FAILURES.get(label,label if label in SAFE_PHASES else "unverified")
        print("Original startup prefab:",f"phase={stage} awake_verified=false")
        return 1
    return 0


if __name__=="__main__":
    raise SystemExit(main())
