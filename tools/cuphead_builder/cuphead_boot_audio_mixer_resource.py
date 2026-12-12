"""Private resource closure for the original AudioManagerMixer.GetGroups path.

This authenticates the authored group references, not playback or SetChannels.
The caller must keep the returned object identities private.
"""
from hashlib import sha256

from .cuphead_collision_layout import blob, rows, table_name, type_name
from .cuphead_dialoguer_resource import Resources
from .cuphead_stage_audio_links import (
    GROUP_CLASSES, MIXER_CLASSES, follow_serialized_mixer_class, verified_mixer_group,
)
from .cuphead_startup_prefab_source import GAME, lookup_boot_resource, need, startup_phase
from .cuphead_transform_list_proof import at, exact_body


OWNER=0x3cc
GROUPS=0x3cd
GROUP_NAMES=(
    "_master", "_master_Options", "_bgm_Options", "_sfx_Options", "_bgm", "_levelBgm",
    "_musicSting", "_sfx", "_levelSfx", "_ambience", "_creatures", "_announcer",
    "_super", "_noise", "_noiseConstant", "_noiseShortterm", "_noise1920s",
)
INIT_HASH="2a3c9d597e308b2d9fcd0e5a1d2e8dcb374596ed88f90248e7b1d6ea8c8535ec"
GROUPS_HASH="d2935542fede60f4b1750a68cba8d7f23c4f94c8c43fad004d3c59a5ba2b9271"


def prove(md, game):
    """Join pinned original method bodies to their exact generic/core scopes."""
    t=md.game.net.mdtables
    label="boot_mixer_resource_metadata_unverified"
    init,_=exact_body(md.game,game,OWNER,0xc96,"Init","000001",
                      "ldsfld ldnull call brfalse ldstr call stsfld ret",
                      {0:0x04001627,2:0x0a000003,5:0x2b000062,6:0x04001627},{3:7})
    groups,_=exact_body(md.game,game,OWNER,0xc98,"GetGroups","0000128f34",
                        "call ldsfld ldfld ret",{0:0x06000c96,1:0x04001627,2:0x04001629})
    for body,digest in ((init,INIT_HASH),(groups,GROUPS_HASH)):
        need(sha256(b"".join(i.get_bytes() for i in body)).hexdigest()==digest,label)

    owner=at(t,"TypeDef",OWNER)
    group=at(t,"TypeDef",GROUPS)
    need(type_name(owner)=="AudioManagerMixer" and type_name(group)=="Groups" and
         any(x.NestedClass.row is group and x.EnclosingClass.row is owner for x in rows(t,"NestedClass")) and
         table_name(owner.Extends)=="TypeRef",label)
    _,base,scope=md.resolve_ref(t,owner.Extends.row)
    need(scope=="UnityEngine.CoreModule" and type_name(base)=="UnityEngine.MonoBehaviour",label)
    need(len(group.FieldList)==len(GROUP_NAMES),label)
    for cls,rid,name,sig,static in (
        (owner,0x1627,"Manager","06128f30",True),
        (owner,0x1628,"mixer","06128091",False),
        (owner,0x1629,"audioGroups","06128f34",False),
        *((group,0x162a+i,name,"06128095",False) for i,name in enumerate(GROUP_NAMES)),
    ):
        field=at(t,"Field",rid)
        need(any(x.row is field for x in cls.FieldList) and str(field.Name)==name and
             blob(field.Signature).hex()==sig and bool(field.Flags.fdStatic)==static and
             not field.Flags.fdNotSerialized,label)
    for rid,name in ((0x24,"UnityEngine.Audio.AudioMixer"),(0x25,"UnityEngine.Audio.AudioMixerGroup")):
        _,linked,scope=md.resolve_ref(t,at(t,"TypeRef",rid))
        need(scope=="UnityEngine.AudioModule" and type_name(linked)==name,label)

    spec=at(t,"MethodSpec",0x62)
    need(blob(spec.Instantiation).hex()=="0a01128f30" and table_name(spec.Method)=="MemberRef",label)
    for member,cls,name,sig in (
        (spec.Method.row,"UnityEngine.Resources","Load","1001011e000e"),
        (at(t,"MemberRef",3),"UnityEngine.Object","op_Equality","000202128205128205"),
    ):
        need(str(member.Name)==name and blob(member.Signature).hex()==sig and
             table_name(member.Class)=="TypeRef",label)
        core,linked,scope=md.resolve_ref(t,member.Class.row)
        # CLR signature type tokens are module-local. Validate the raw game
        # reference above; UnityEngine.Object tokens need rebasing in Core.
        linked_sig=sig if name=="Load" else None
        if linked_sig is None:
            rid=next(i for i,row in enumerate(rows(core,"TypeDef"),1) if row is linked)
            coded=(rid<<2)
            encoded=bytes((coded,)) if coded<0x80 else bytes((0x80 | (coded>>8),coded&255))
            linked_sig=(b"\x00\x02\x02\x12"+encoded+b"\x12"+encoded).hex()
        need(scope=="UnityEngine.CoreModule" and type_name(linked)==cls and
             sum(str(x.row.Name)==name and blob(x.row.Signature).hex()==linked_sig and
                 x.row.Flags.mdStatic for x in linked.MethodList)==1,label)
    token=init[4].operand.value
    need(token>>24==0x70,label)
    key=getattr(md.game.net.user_strings.get(token&0xffffff),"value",None)
    need(type(key) is str and key and key.isascii() and len(key)<=240 and
         all(0x20<=ord(c)<0x7f for c in key),label)
    return key


def authored_links(resources,key):
    """Resolve the original resource component and its typed mixer PPtrs."""
    with startup_phase("mixer_resource_table"):
        source,pointer=lookup_boot_resource(resources.manager_trees(),key)
    from .cuphead_stage_graph import generate_script_payload, resolve_reference, script_header
    with startup_phase("mixer_resource_component"):
        direct=None
        try:
            root=resources.follow(source,pointer,"GameObject")
        except ValueError:
            direct=resources.follow(source,pointer,"MonoBehaviour")
            _,component=resources.reader(direct)
            root=resources.follow(direct,script_header(component)["m_GameObject"],"GameObject")
        links=resources.read(root).get("m_Component")
        need(type(links) is list and 0<len(links)<=128,"boot_mixer_component_list_unverified")
        resolver=resources.resolver
        root_path=resolver.paths_by_name[root[0]]
        matches=[]
        for item in links:
            ref=item.get("component")
            resolved=resolve_reference("",ref["m_FileID"],ref["m_PathID"],resolver.cache[root_path],
                                       resolver.external_lists[root_path],resolver)
            need(resolved["status"] in ("resolved_local","resolved_external"),"boot_mixer_unresolved_component")
            if resolved.get("target_type")!="MonoBehaviour":
                continue
            node=resources.follow(root,ref,"MonoBehaviour")
            path,obj=resources.reader(node)
            header=script_header(obj)
            owner=resources.follow(node,header.get("m_GameObject"),"GameObject")
            need(owner==root,"boot_mixer_wrong_component_owner")
            script=resources.read(resources.follow(node,header.get("m_Script"),"MonoScript"))
            if (script.get("m_AssemblyName"),script.get("m_Namespace"),script.get("m_ClassName")) not in (
                (GAME,"","AudioManagerMixer"),("Assembly-CSharp","","AudioManagerMixer")
            ):
                continue
            expected=("mixer","audioGroups")
            try:
                tree=resources.read(node)
            except ValueError:
                tree={}
            if not all(k in tree for k in expected):
                tree,_=generate_script_payload(obj,header,resolver.cache[path],resolver.external_lists[path],
                                               resolver.readers[path],resolver,resolver.schemas)
            matches.append((node,path,tree))
        need(len(matches)==1 and (direct is None or direct==matches[0][0]),"boot_mixer_type_not_unique")
    with startup_phase("mixer_resource_group_graph"):
        node,path,tree=matches[0]
        mixer,groups=group_links(resources,path,tree)
        return node,mixer,groups


def group_links(resources,path,tree):
    resolver=resources.resolver
    mixer=follow_serialized_mixer_class(path,tree.get("mixer"),MIXER_CLASSES,resolver).target
    group_fields=tree.get("audioGroups")
    need(mixer is not None and type(group_fields) is dict and tuple(group_fields)==GROUP_NAMES,
         "boot_mixer_authored_group_shape_unverified")
    result=[]
    for name in GROUP_NAMES:
        link=follow_serialized_mixer_class(path,group_fields[name],GROUP_CLASSES,resolver)
        if link.status=="explicit_null":
            result.append(None)
            continue
        need(link.target is not None and verified_mixer_group(link,resolver)==link,
             "boot_mixer_group_graph_unverified")
        group=link.target[:2]
        owner_path,_=resources.reader(group)
        actual=follow_serialized_mixer_class(owner_path,resources.read(group).get("m_AudioMixer"),
                                             MIXER_CLASSES,resolver).target
        need(actual==mixer,"boot_mixer_group_wrong_owner")
        result.append(link.target)
    return mixer,tuple(result)


def original_links(md,game,data):
    import UnityPy
    key=prove(md,game)
    return authored_links(Resources(data,UnityPy.load),key)
