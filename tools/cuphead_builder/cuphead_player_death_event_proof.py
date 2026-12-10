"""Authenticate original PlayerStatsManager closed event storage and CAS loops."""
from hashlib import sha256

try:
    from .cuphead_collision_layout import blob, rows, table_name, type_name, CilMethodBody, _DnfileMethodBodyReader
    from .cuphead_levels_values_proof import signed_member
    from .cuphead_player_manager_store_proof import body_code_bytes
    from .cuphead_player_support_layout import STATS, layout_from_metadata
    from .cuphead_transform_list_proof import CLR, GAME, at, exact_body, exact_method
except ImportError:
    from cuphead_collision_layout import blob, rows, table_name, type_name, CilMethodBody, _DnfileMethodBodyReader
    from cuphead_levels_values_proof import signed_member
    from cuphead_player_manager_store_proof import body_code_bytes
    from cuphead_player_support_layout import STATS, layout_from_metadata
    from cuphead_transform_list_proof import CLR, GAME, at, exact_body, exact_method

OWNER, DELEGATE, FIELD, CAS = 0x02000ad3, 0x02000ada, 0x04004919, 0x2b0002bd
ADD, REMOVE, INVOKE = 0x060042bd, 0x060042be, 0x06004308
CAS_SIG="1001031e00101e001e001e00"
OPS="ldarg.0 ldfld stloc.0 ldloc.0 stloc.1 ldarg.0 ldflda ldloc.1 ldarg.1 call castclass ldloc.0 call stloc.0 ldloc.0 ldloc.1 bne.un ret"


class PlayerDeathEventProofError(ValueError):
    pass


def need(ok, label):
    if not ok:
        raise PlayerDeathEventProofError(label)


def verify_event_metadata(tables, owner, delegate, accessors):
    event_maps=[m for m in rows(tables,"EventMap") if m.Parent.row is owner]
    need(len(event_maps)==1,"player_death_event_owner_unverified")
    events=[x.row for x in event_maps[0].EventList if str(x.row.Name)=="OnPlayerDeathEvent"]
    need(len(events)==1 and table_name(events[0].EventType)=="TypeDef" and
         events[0].EventType.row is delegate,"player_death_event_type_unverified")
    assoc=[m for m in rows(tables,"MethodSemantics") if m.Association.row is events[0]]
    need(len(assoc)==2 and all(table_name(m.Association)=="Event" for m in assoc)
         and all(sum(m.Method.row is target and m.struct.Semantics==flag for m in assoc)==1
                 for target,flag in zip(accessors,(8,16))),"player_death_event_accessor_links_unverified")


def verify_digest(pe, audit, owner, rid, name, sig, digest, *condition):
    raw,_=exact_body(pe,audit,owner,rid,name,sig,*condition)
    need(sha256(b"".join(i.get_bytes() for i in raw)).hexdigest()==digest,
         "player_death_event_original_body_unverified")
    return raw


def prove_player_death_event(md, game, mono_audit):
    pe=md.game
    t=pe.net.mdtables
    mono=md.load(md.directory/CLR)
    mt=mono.net.mdtables
    clr=at(mt,"Assembly",1)
    owner,delegate=(at(t,"TypeDef",k&0xffffff) for k in (OWNER,DELEGATE))
    backing=at(t,"Field",FIELD&0xffffff)
    need(str(at(t,"Assembly",1).Name)=="Assembly-CSharp" and type_name(owner)=="PlayerStatsManager"
         and type_name(delegate)=="OnPlayerDeathHandler" and str(backing.Name)=="OnPlayerDeathEvent"
         and blob(backing.Signature).hex()=="0612ab68" and backing.Flags.fdPrivate and not backing.Flags.fdStatic
         and not backing.Flags.fdLiteral and not backing.Flags.fdHasFieldRVA
         and any(e.row is backing for e in owner.FieldList),"player_death_event_backing_unverified")
    methods=[]
    for tok,name,member,digest in (
        (ADD,"add_OnPlayerDeathEvent",0x35d,"1847aa875d79a2c0c95bd50a5dcd3e76ff63f01ac6123b9ec578db6567d44c9f"),
        (REMOVE,"remove_OnPlayerDeathEvent",0x394,"22a7185bf7f02d81c42caab2d9df61396e8bb0dfc9bd7b058c96ea57564ef6d8"),
    ):
        rid=tok&0xffffff
        method=exact_method(t,OWNER&0xffffff,rid,name,"20010112ab68")
        need(method.Flags.mdPublic and method.Flags.mdSpecialName and not method.Flags.mdVirtual
             and not method.Flags.mdStatic and game[tok]["assembly"]==GAME,"player_death_event_accessor_unverified")
        verify_digest(pe,game,OWNER&0xffffff,rid,name,"20010112ab68",digest,OPS,
                      {1:FIELD,6:FIELD,9:0x0a000000|member,10:DELEGATE,12:CAS},{16:3})
        methods.append(method)
        signed_member(t,clr,member,"System.Delegate","Combine" if tok==ADD else "Remove","0002127112711271")
    verify_event_metadata(t,owner,delegate,methods)
    spec=at(t,"MethodSpec",CAS&0xffffff)
    need(table_name(spec.Method)=="MemberRef" and blob(spec.Instantiation).hex()=="0a0112ab68",
         "player_death_event_cas_instantiation_unverified")
    match=[r for r,m in enumerate(rows(t,"MemberRef"),1) if m is spec.Method.row]
    need(len(match)==1,"player_death_event_cas_scope_unverified")
    signed_member(t,clr,match[0],"System.Threading.Interlocked","CompareExchange",CAS_SIG)
    native=exact_method(mt,0x611,0x38c4,"CompareExchange",CAS_SIG)
    need(type_name(at(mt,"TypeDef",0x611))=="System.Threading.Interlocked" and native.Flags.mdStatic
         and not native.Rva and native.ImplFlags.miInternalCall,"player_death_event_native_cas_unverified")
    for rid,name,digest in (
        (0x3af,"Combine","a5da96d2d6613ac0f02d4ebed11688f67541dab84fb5ff5930faa47396c0958a"),
        (0x3b2,"Remove","ba2076168c82588b1334791b8b29eee564d43dd7877e21b8e6d5f02518f49760"),
    ):
        verify_digest(mono,mono_audit,0x27,rid,name,"000212809c12809c12809c",digest)
    raw=verify_digest(pe,game,OWNER&0xffffff,0x42e3,"OnStatsDeath","200001",
        "1acc02cb051f697936babeda945971b191a4c494b7e8abb01a505bbb9ae71c76")
    expected=(0x23d648,0x23d64d,0x23d653,0x23d663)
    actual=tuple(i.offset for i in raw if i.offset in expected)
    need(actual==expected,"player_death_event_dispatch_unverified")
    return {"owner":OWNER,"field":FIELD,"delegate":DELEGATE,"add":ADD,"remove":REMOVE,
            "cas":CAS,"native_cas":0x060038c4,"invoke":INVOKE,"dispatch_sites":expected,
            "covers_managed_field_layout":False,"covers_event_execution":False}

def checked_player_death_field_layout(layout):
    """Cross-check the independently bound exact ARM32 class member."""
    field_key=f"0x{FIELD:08x}"
    shape=layout.get("reference_slot_shapes",{}).get(field_key,{})
    field=layout.get("fields",{}).get(field_key,{})
    payload=layout.get("object_sizes",{}).get(STATS)
    offset=field.get("offset")
    need(layout.get("assembly")==GAME and
         layout.get("authoritative_component",{}).get("typedef_token")==OWNER and
         layout.get("authoritative_component",{}).get("instance_payload_bytes")==payload and
         field.get("owner_token")==STATS and field.get("symbol")=="PlayerStatsManager::OnPlayerDeathEvent" and
         field.get("signature_hex")=="0612ab68" and field.get("object_size")==payload and
         type(payload) is int and 4<=payload<=65532 and not payload&3 and
         type(offset) is int and 0<=offset<=payload-4 and not offset&3 and
         shape.get("shape")=="class" and shape.get("raw_type_token")==f"0x{DELEGATE:08x}" and shape.get("width")==4,
         "player_death_event_field_layout_unverified")
    return {"owner":OWNER,"field":FIELD,"delegate":DELEGATE,"payload_bytes":payload,"offset":offset}


DIRECT_FIELD_SITES={
    ADD:((0x23c52d,"ldfld"),(0x23c536,"ldflda")),
    REMOVE:((0x23c565,"ldfld"),(0x23c56e,"ldflda")),
    0x060042e3:((0x23d648,"ldfld"),(0x23d653,"ldfld")),
}


def verify_direct_uses(pe):
    """The only raw addresses are the two authenticated CAS accessor loops."""
    t=pe.net.mdtables
    need(not any(str(row.Name)=="OnPlayerDeathEvent" and blob(row.Signature).hex()=="0612ab68"
                 for row in rows(t,"MemberRef")),"player_death_event_field_alias_unverified")
    raw=FIELD.to_bytes(4,"little")
    found={}
    for rid,row in enumerate(rows(t,"MethodDef"),1):
        if not row.Rva or not row.ImplFlags.miIL or row.Flags.mdPinvokeImpl:
            continue
        if raw not in body_code_bytes(pe,int(row.Rva)):
            continue
        il=CilMethodBody(_DnfileMethodBodyReader(pe,row)).instructions
        sites=tuple((i.offset,i.opcode.name) for i in il if getattr(i.operand,"value",None)==FIELD)
        if sites:
            found[0x06000000|rid]=sites
    need(found==DIRECT_FIELD_SITES,"player_death_event_additional_field_access")
    return found


def prove_player_death_field_abi(md, game, mono_audit):
    """Bind the raw event metadata and native member layout from one image."""
    prove_player_death_event(md,game,mono_audit)
    digest=sha256(bytes(md.game.__data__)).hexdigest()
    layout=layout_from_metadata(md,digest,STATS)
    return {**checked_player_death_field_layout(layout),"accesses":verify_direct_uses(md.game)}
