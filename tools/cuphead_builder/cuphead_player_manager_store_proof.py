"""Private source proof of PlayerManager's original controller dictionary.

It proves one static publisher and scoped managed entry points, not a two-slot
substitute. The source setter can add arbitrary signed keys. GetAllPlayers
returns a live Values collection and its behavior is not implemented here.
"""
from hashlib import sha256

try:
    from .cuphead_collision_layout import blob, identity, rows, table_name, type_name
    from .cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
    from .cuphead_playerid_format_proof import playerid_literal_rows
    from .cuphead_playerinput_layout import prove_local_enum_i4
    from .cuphead_puzzle_list_remove_proof import verify_equatable
    from .cuphead_transform_list_proof import CLR,GAME,COMPARER,at,check_generic_local,exact_body,exact_method,mono_member,same_assembly
except ImportError:
    from cuphead_collision_layout import blob, identity, rows, table_name, type_name
    from cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
    from cuphead_playerid_format_proof import playerid_literal_rows
    from cuphead_playerinput_layout import prove_local_enum_i4
    from cuphead_puzzle_list_remove_proof import verify_equatable
    from cuphead_transform_list_proof import CLR,GAME,COMPARER,at,check_generic_local,exact_body,exact_method,mono_member,same_assembly

OWNER, CONTROLLER, DICTIONARY = 0xacb, 0x9d2, 0xff
BACKING=0x040048cd
CLOSED="151225020812a748"
MEMBERS={
    0xb18:(".ctor","200001",0xc6f),
    0xb19:("Add","20020113001301",0xc99),
    0xb2e:("set_Item","20020113001301",0xc8e),
    0xb2f:("get_Item","200113011300",0xc8d),
}
GAME_BODIES=(
    (0x4255,"Awake","000001","7bbd10abe53cec77f8d882d293b77b9f8d8115b92284be0053970fbdf810a88c"),
    (0x4270,"SetPlayer","00020111ab2012a748","31ee76e066d4c49afdd706f265a17ff00a23b626d0c8e752fc6b6f9a382d6b16"),
    (0x4271,"ClearPlayer","00010111ab20","485823f24df8ed4eed5458cc9abab27fe6a5fab5669b1bb7e0107afd9f0376ae"),
    (0x4272,"ClearPlayers","000001","96b82c36dd8dc5ea841ce3dd6f77a266649ca05fafeae1af45573c0919765cf4"),
    (0x4273,"GetPlayer","000112a74811ab20","333ebee36f61811c79a06c6b9c6c932f24897c2328e88af10c19ecfc5d7b27ec"),
    (0x427a,"GetAllPlayers","000015128265020812a748","1b5792c27822896f9304689cf1280ba8ba08ce3b5bfee90c793987224dea3ab2"),
)
MONO_BODIES=(
    (DICTIONARY,0xc6f,".ctor","200001","9b068c130caa88dc291a4756abe7c8c64b71e271cadb57b0fb52522455950acc"),
    (DICTIONARY,0xc8f,"Init","200201081512842c011300","d2c62133216eb3fb820df928dffc4a930c9c0e57926a3badcd349b1892bcebf2"),
    (DICTIONARY,0xc8d,"get_Item","200113011300","5537817e30528dd1a05b3c6e7c7acdfaa749e329b70a09f9b28f76cd19bd71cb"),
    (DICTIONARY,0xc8e,"set_Item","20020113001301","c2e70a6440618e8a7ed50161edd76b6e5607c962c8303a4ca3b28fcef54ca065"),
    (DICTIONARY,0xc99,"Add","20020113001301","75978dcd0d92a118e8f9253439953e99d3a5c2d6c9662f5ebe967b9a52f5cfcb"),
    (COMPARER,0xce8,".cctor","000001","47668ed22ae0e349f1406416b7889d8e7cf22b6988e24a15cf1c8c4123a50083"),
    (COMPARER,0xced,"get_Default","000015128418011300","2c4e43abc96e276cfcc8769e466045b2f4bc6fdc14f7cd6814896c5a387ba138"),
    (0x33,0x513,"IsAssignableFrom","2001021280cc","378611fa3cea0ee71b16be4949516d957f841f688499bada2f1300f366b0823c"),
    (0x108,0xcf2,"GetHashCode","2001081300","c2401190ef174f17918a0041c4884d0685495c7da39f353fc2397c5286ac88af"),
    (0x108,0xcf3,"Equals","20020213001300","a4b84e35bde7650ff81476527bf9b8e654198514b28ee2554d09c77f05f4afa9"),
    (6,0x56,"GetHashCode","200008","bdc3696ef24fc9d1aab2821f4e391cc140d2e2aa67786345d897483ac8d291dd"),
    (6,0x58,"Equals","20010208","375fe4b2d420168c3ac5e29ed9ee7a819405bdadff68b224d87a97f95fd85401"),
)
AWAKE_SITES=(
    (0x23aac6,"newobj",0x0a000b18),(0x23aacb,"stsfld",BACKING),
    (0x23aad0,"ldsfld",BACKING),(0x23aad5,"ldc.i4.0",None),(0x23aad6,"ldnull",None),
    (0x23aad7,"callvirt",0x0a000b19),(0x23aadc,"ldsfld",BACKING),
    (0x23aae1,"ldc.i4.1",None),(0x23aae2,"ldnull",None),(0x23aae3,"callvirt",0x0a000b19),
)

class PlayerManagerStoreError(ValueError):
    pass


def need(ok,label):
    if not ok:
        raise PlayerManagerStoreError(label)


def raw_token(op):
    return getattr(op.operand,"value",None)


def verify_awake_prefix(ins):
    need(tuple((i.offset,i.opcode.name,raw_token(i)) for i in ins[2:12])==AWAKE_SITES,
         "player_manager_awake_prefix_unverified")


def verify_digest(pe,methods,owner,rid,name,sig,expected):
    raw,_=exact_body(pe,methods,owner,rid,name,sig)
    need(sha256(b"".join(i.get_bytes() for i in raw)).hexdigest()==expected,
         "player_manager_signed_body_unverified")
    return raw


def body_code_bytes(pe,rva):
    first=pe.get_data(rva,1)
    need(len(first)==1,"player_manager_inaccessible_cil_header")
    kind=first[0]&3
    if kind==2:
        start,length=1,first[0]>>2
    else:
        head=pe.get_data(rva,12)
        need(kind==3 and len(head)==12,"player_manager_invalid_cil_header")
        start=(head[1]>>4)*4
        length=int.from_bytes(head[4:8],"little")
        need(start>=12 and length<=4*1024*1024,"player_manager_cil_limits_unverified")
    code=pe.get_data(rva+start,length)
    need(len(code)==length,"player_manager_inaccessible_cil_body")
    return code


def direct_backing_uses(pe,tables,game):
    """Find and re-decode CIL candidates without treating operand bytes as IL."""
    wanted=BACKING.to_bytes(4,"little")
    actual={}
    for rid,method in enumerate(rows(tables,"MethodDef"),1):
        if not method.Rva or not method.ImplFlags.miIL or method.Flags.mdPinvokeImpl:
            continue
        if wanted not in body_code_bytes(pe,int(method.Rva)):
            continue
        decoded=CilMethodBody(_DnfileMethodBodyReader(pe,method)).instructions
        sites=tuple((i.offset,i.opcode.name) for i in decoded if raw_token(i)==BACKING)
        if sites:
            actual[0x06000000|rid]=sites
    expected={}
    for tok,method in game.items():
        sites=tuple((i["offset"],i["opcode"]) for i in method.get("instructions") or []
                    if isinstance(i.get("operand"),dict) and i["operand"].get("table")=="Field"
                    and i["operand"].get("rid")==BACKING&0xffffff)
        if sites:
            expected[tok]=sites
    need(actual==expected and all(op in ("ldsfld","stsfld") for items in actual.values() for _,op in items)
         and tuple((tok,offset) for tok,items in actual.items() for offset,op in items if op=="stsfld")==
         ((0x06004255,0x23aacb),),"player_manager_backing_writes_unverified")
    return actual


def verify_comparer(pe,methods):
    t=pe.net.mdtables
    for owner,rid,name,sig,digest in MONO_BODIES:
        verify_digest(pe,methods,owner,rid,name,sig,digest)
    verify_equatable(t)
    comparer=at(t,"TypeDef",0x108)
    need(type_name(comparer)=="System.Collections.Generic.GenericEqualityComparer`1"
         and not any(link.Class.row is comparer for link in rows(t,"MethodImpl")),
         "player_manager_generic_comparer_unverified")
    check_generic_local(comparer.Extends,COMPARER,b"\x01\x13\x00")
    base=at(t,"TypeDef",COMPARER)
    interface_rows=[link.Interface for link in rows(t,"InterfaceImpl")
                    if link.Class.row is base and table_name(link.Interface)=="TypeSpec"
                    and blob(link.Interface.row.Signature).hex()=="1512842c011300"]
    need(len(interface_rows)==1,"player_manager_equality_interface_unverified")
    check_generic_local(interface_rows[0],0x10b,b"\x01\x13\x00")
    for rid,name,sig in ((0xceb,"GetHashCode","2001081300"),(0xcec,"Equals","20020213001300")):
        flags=exact_method(t,COMPARER,rid,name,sig).Flags
        need(flags.mdVirtual and flags.mdAbstract and not flags.mdStatic,
             "player_manager_abstract_comparer_slots_unverified")

    for rid,owner,name,sig,rest in (
        (0x74,DICTIONARY,"Init","200201081512842c011300",b"\x02\x13\x00\x13\x01"),
        (0xae,COMPARER,"get_Default","000015128418011300",b"\x01\x13\x00"),
        (0x95,0x10b,"GetHashCode","2001081300",b"\x01\x13\x00"),
        (0x99,0x10b,"Equals","20020213001300",b"\x01\x13\x00"),
        (0xeb,0xe,"Equals","2001021300",b"\x01\x13\x00"),
    ):
        mono_member(t,rid,owner,name,sig,rest)
    need(blob(at(t,"TypeSpec",0x67).Signature)==bytes.fromhex("1300") and
         blob(at(t,"TypeSpec",0x84).Signature)==bytes.fromhex("151238011300") and
         blob(at(t,"TypeSpec",0x85).Signature)==bytes.fromhex("1300") and
         blob(at(t,"TypeSpec",0x89).Signature)==bytes.fromhex("1300"),
         "player_manager_dictionary_generic_context_unverified")
    for owner,rid,name,sig,reuse in (
        (0x108,0xcf2,"GetHashCode","2001081300",True),(0x108,0xcf3,"Equals","20020213001300",True),
        (6,0x56,"GetHashCode","200008",True),(2,5,"GetHashCode","200008",False),
    ):
        flags=exact_method(t,owner,rid,name,sig).Flags
        need(flags.mdVirtual and bool(flags.mdReuseSlot)==reuse and not flags.mdStatic,
             "player_manager_comparer_slot_unverified")


def prove_player_manager_store(md,game,mono_methods):
    tables=md.game.net.mdtables
    own=at(tables,"TypeDef",OWNER)
    field=at(tables,"Field",BACKING&0xffffff)
    need(str(at(tables,"Assembly",1).Name)=="Assembly-CSharp" and type_name(own)=="PlayerManager"
         and type_name(at(tables,"TypeDef",CONTROLLER))=="AbstractPlayerController"
         and any(e.row is field for e in own.FieldList) and str(field.Name)=="players"
         and blob(field.Signature).hex()=="06"+CLOSED
         and field.Flags.fdStatic and field.Flags.fdPrivate and not field.Flags.fdInitOnly
         and not field.Flags.fdHasFieldRVA,"player_manager_backing_field_unverified")
    # Disallow a second metadata token naming this private field in the image.
    need(not any(str(m.Name)=="players" and blob(m.Signature).hex()=="06"+CLOSED
                 for m in rows(tables,"MemberRef")),"player_manager_backing_alias_unverified")
    prove_local_enum_i4(md,rows(tables,"TypeDef"),0x2b20)
    literals=playerid_literal_rows(tables,at(tables,"TypeDef",0xac8))
    need(dict((name,key) for key,name in literals).get("PlayerOne")==0 and
         dict((name,key) for key,name in literals).get("PlayerTwo")==1,
         "player_manager_authored_slot_values_unverified")
    mono=md.load(md.directory/CLR)
    clr=mono.net.mdtables
    asm=rows(clr,"Assembly")
    dictionary=at(clr,"TypeDef",DICTIONARY)
    ref=at(tables,"TypeRef",9)
    need(len(asm)==1 and identity(asm[0])[-1].hex()=="b77a5c561934e089"
         and type_name(ref)==type_name(dictionary)=="System.Collections.Generic.Dictionary`2"
         and same_assembly(ref.ResolutionScope,asm[0],"mscorlib")
         and sorted(p.Number for p in rows(clr,"GenericParam") if p.Owner.row is dictionary)==[0,1],
         "player_manager_dictionary_scope_unverified")
    for rid,(name,sig,local) in {**MEMBERS,0xb30:("get_Values","2000151282650213001301",None)}.items():
        m=at(tables,"MemberRef",rid)
        need(str(m.Name)==name and blob(m.Signature).hex()==sig and table_name(m.Class)=="TypeSpec"
             and blob(m.Class.row.Signature).hex()==CLOSED,"player_manager_closed_member_unverified")
        if local is not None:
            target=exact_method(clr,DICTIONARY,local,name,sig)
            need(not target.Flags.mdStatic and not target.Flags.mdAbstract and target.Rva,
                 "player_manager_dictionary_target_unverified")
    for rid,name,sig,digest in GAME_BODIES:
        raw=verify_digest(md.game,game,OWNER,rid,name,sig,digest)
        need(game[0x06000000|rid]["assembly"]==GAME and
             exact_method(tables,OWNER,rid,name,sig).Flags.mdStatic,
             "player_manager_entrypoint_scope_unverified")
        if rid==0x4255:
            verify_awake_prefix(raw)
    uses=direct_backing_uses(md.game,tables,game)
    verify_comparer(mono,mono_methods)
    return {"field":BACKING,"closed_spec":CLOSED,"key_type":"signed_int32","value_type":0x020009d2,
            "awake_method":0x06004255,"construct_site":0x23aac6,"publish_site":0x23aacb,
            "seed_add_sites":(0x23aad7,0x23aae3),"seed_keys":(0,1),
            "set_sites":{0x06004270:(0x23bd52,),0x06004271:(0x23bd60,),0x06004272:(0x23bd74,0x23bd80)},
            "get_sites":{0x06004273:(0x23bd8d,)},"live_value_view_site":(0x0600427a,0x23bec0),
            "signed_key_equality":"exact_bits","signed_key_hash":"original_int32_word",
            "direct_field_uses":uses,"covers_rewired":False,"covers_runtime_dictionary":False}
