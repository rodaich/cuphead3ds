"""Authenticate the two authored revive event slots and their real call sites."""
from hashlib import sha256

try:
    from .cuphead_collision_layout import blob, rows, table_name, type_name, CilMethodBody, _DnfileMethodBodyReader
    from .cuphead_levels_values_proof import signed_member
    from .cuphead_player_death_event_proof import OPS, CAS_SIG
    from .cuphead_player_manager_store_proof import body_code_bytes
    from .cuphead_player_revive_slots_proof import DELEGATE, EFFECT, INVOKE, SIG
    from .cuphead_transform_list_proof import CLR, GAME, at, exact_body, exact_method
except ImportError:
    from cuphead_collision_layout import blob, rows, table_name, type_name, CilMethodBody, _DnfileMethodBodyReader
    from cuphead_levels_values_proof import signed_member
    from cuphead_player_death_event_proof import OPS, CAS_SIG
    from cuphead_player_manager_store_proof import body_code_bytes
    from cuphead_player_revive_slots_proof import DELEGATE, EFFECT, INVOKE, SIG
    from cuphead_transform_list_proof import CLR, GAME, at, exact_body, exact_method

PRE,REV=0x0400440C,0x0400440D
CAS,NATIVE_CAS=0x2B000288,0x060038C4
ACCESSORS={
    PRE:("OnPreReviveEvent",(0x06003CAD,0x1c8bd5,0x1c8bde,"fc92f93dfe85d8049a9760d06cb482b99acd72e824bd7cc6f2b5d2607ec955ff"),
         (0x06003CAE,0x1c8c0d,0x1c8c16,"931ea96498689be3bc6d6bddeb060db025629abc2197657c9c150812441dac0d")),
    REV:("OnReviveEvent",(0x06003CAF,0x1c8c45,0x1c8c4e,"3d3813c4eaf60a327b19913e2fe13fd6965cb11fa51f0700bc9154afc54bcb60"),
         (0x06003CB0,0x1c8c7d,0x1c8c86,"756fb77f45a450367c4a5873c7f90fa425a0dbbde3b0e94115e0c551d74de831")),
}
DISPATCH={
    0x06003CB7:("OnParrySwitch",PRE,0x1c8f93,0x1c8f9e,0x1c8fae,0x1c8fb3,None,
                "c8358a620545fc4833dbc0cb49f23b112255ca1776e2f2799d6823037a48f766"),
    0x06003CB8:("OnReviveParryAnimComplete",REV,0x1c9009,0x1c9014,0x1c9024,0x1c9029,0x1c902b,
                "0b2be4a51cd8b03d2cf2a0c48ebb0d40b19d1588331145694d4117d1b083ff94"),
    0x06003CB9:("ReviveOutOfFrame",PRE,0x1c9103,0x1c910e,0x1c9119,0x1c911e,None,
                "1d774e8775a9c9468bad722cb9ab83fd3525c096ee81d2e31932cf3825d98d67"),
    0x06003CBA:("OnReviveStealAnimComplete",REV,0x1c9156,0x1c9161,0x1c9171,0x1c9176,0x1c9178,
                "9d397653686cbda7bdf85d2ce480588ee16d813594bf481ad727a2532e988a4b"),
}


class ReviveEventProofError(ValueError):
    pass


def need(ok,tag):
    if not ok:
        raise ReviveEventProofError(tag)


def tok(i):
    return getattr(i.operand,"value",None)


def digest(il,expected):
    need(sha256(b"".join(i.get_bytes() for i in il)).hexdigest()==expected,"revive_event_original_body_unverified")


def dispatch_flow(raw,spec):
    name,field,read,reload,invoke,skip,clear,_=spec
    positions={o.offset:i for i,o in enumerate(raw)}
    i=positions[read]
    j=positions[invoke]
    source=(("ldloc.1",None),("callvirt",0x06003b1f)) if name=="ReviveOutOfFrame" else (
        ("ldarg.0",None),("call",0x06000956),("callvirt",0x0a000170))
    need(tuple((o.opcode.name,tok(o)) for o in raw[i-1:j+1])==
         (("ldarg.0",None),("ldfld",field),("brfalse",None),("ldarg.0",None),("ldfld",field))+
         source+(("callvirt",INVOKE),) and raw[i+1].operand==skip and raw[i+3].offset==reload
         and raw[j+1].offset==skip,"revive_event_call_receiver_or_vector_unverified")
    if clear is not None:
        need(tuple((o.opcode.name,tok(o)) for o in raw[j+1:j+4])==
             (("ldarg.0",None),("ldnull",None),("stfld",field)) and raw[j+3].offset==clear,
             "revive_event_clear_after_dispatch_unverified")
    return "controller_center" if name=="ReviveOutOfFrame" else "effect_world_position"


def raw_accesses(pe):
    expected={f:{} for f in ACCESSORS}
    for f,(_,a,r) in ACCESSORS.items():
        for m,load,address,_ in (a,r):
            expected[f][m]=((load,"ldfld"),(address,"ldflda"))
    for m,(_,f,first,second,_,_,clear,_) in DISPATCH.items():
        expected[f][m]=((first,"ldfld"),(second,"ldfld"))+(((clear,"stfld"),) if clear else ())
    t=pe.net.mdtables
    found={f:{} for f in ACCESSORS}
    for rid,row in enumerate(rows(t,"MethodDef"),1):
        if not row.Rva or not row.ImplFlags.miIL or row.Flags.mdPinvokeImpl:
            continue
        code=body_code_bytes(pe,int(row.Rva))
        if not any(f.to_bytes(4,"little") in code for f in ACCESSORS):
            continue
        il=CilMethodBody(_DnfileMethodBodyReader(pe,row)).instructions
        for f in ACCESSORS:
            hits=tuple((o.offset,o.opcode.name) for o in il if tok(o)==f)
            if hits:
                found[f][0x06000000|rid]=hits
    need(found==expected,"revive_event_additional_direct_field_use")
    return found


def prove_player_revive_events(md,game,mono_audit):
    pe=md.game
    t=pe.net.mdtables
    owner=at(t,"TypeDef",EFFECT&0xffffff)
    delegate=at(t,"TypeDef",DELEGATE&0xffffff)
    inv=exact_method(t,DELEGATE&0xffffff,INVOKE&0xffffff,"Invoke",SIG)
    clr_pe=md.load(md.directory/CLR)
    clr_t=clr_pe.net.mdtables
    clr=at(clr_t,"Assembly",1)
    maps=[m for m in rows(t,"EventMap") if m.Parent.row is owner]
    need(str(at(t,"Assembly",1).Name)=="Assembly-CSharp" and type_name(owner)=="PlayerDeathEffect" and
         type_name(delegate)=="OnReviveHandler" and inv.ImplFlags.miRuntime and
         inv.ImplFlags.miManaged and not inv.Rva and inv.Flags.mdVirtual and not inv.Flags.mdStatic and
         len(maps)==1,"revive_event_actual_owner_unverified")
    result={}
    for f,(name,a,r) in ACCESSORS.items():
        backing=at(t,"Field",f&0xffffff)
        flags=backing.Flags
        need(sum(e.row is backing for e in owner.FieldList)==1 and str(backing.Name)==name and
             blob(backing.Signature).hex()=="0612a74c" and flags.fdPrivate and not flags.fdStatic and
             not flags.fdLiteral and not flags.fdHasFieldRVA and not flags.fdInitOnly and not flags.fdHasDefault and
             not any(str(m.Name)==name and blob(m.Signature).hex()=="0612a74c" for m in rows(t,"MemberRef")),
             "revive_event_backing_unverified")
        evt=[e.row for e in maps[0].EventList if str(e.row.Name)==name]
        need(len(evt)==1 and table_name(evt[0].EventType)=="TypeDef" and evt[0].EventType.row is delegate,
             "revive_event_type_unverified")
        assoc=[a for a in rows(t,"MethodSemantics") if a.Association.row is evt[0]]
        need(len(assoc)==2 and all(table_name(a.Association)=="Event" for a in assoc),
             "revive_event_accessor_count_unverified")
        for spec,prefix,flag,member,verb in ((a,"add_",8,0x35d,"Combine"),(r,"remove_",16,0x394,"Remove")):
            method,_,_,pin=spec
            rid=method&0xffffff
            m=exact_method(t,EFFECT&0xffffff,rid,prefix+name,"20010112a74c")
            need(sum(b.Method.row is m and b.struct.Semantics==flag for b in assoc)==1 and
                 m.Flags.mdPublic and m.Flags.mdSpecialName and not m.Flags.mdStatic and not m.Flags.mdVirtual and
                 game[method]["assembly"]==GAME,"revive_event_methodsemantics_unverified")
            il,_=exact_body(pe,game,EFFECT&0xffffff,rid,prefix+name,"20010112a74c",OPS,
                            {1:f,6:f,9:0x0a000000|member,10:DELEGATE,12:CAS},{16:3})
            digest(il,pin)
            signed_member(t,clr,member,"System.Delegate",verb,"0002127112711271")
        result[f]={"name":name,"add":a[0],"remove":r[0],"field_signature":"0612a74c","declaring_type":EFFECT}
    cas=at(t,"MethodSpec",CAS&0xffffff)
    members=[i for i,m in enumerate(rows(t,"MemberRef"),1) if m is cas.Method.row]
    need(blob(cas.Instantiation).hex()=="0a0112a74c" and table_name(cas.Method)=="MemberRef" and
         len(members)==1,"revive_event_cas_instantiation_unverified")
    signed_member(t,clr,members[0],"System.Threading.Interlocked","CompareExchange",CAS_SIG)
    native=exact_method(clr_t,0x611,NATIVE_CAS&0xffffff,"CompareExchange",CAS_SIG)
    need(type_name(at(clr_t,"TypeDef",0x611))=="System.Threading.Interlocked" and native.Flags.mdStatic and
         not native.Rva and native.ImplFlags.miInternalCall,"revive_event_actual_native_cas_unverified")
    for rid,name,pin in (
        (0x3af,"Combine","a5da96d2d6613ac0f02d4ebed11688f67541dab84fb5ff5930faa47396c0958a"),
        (0x3b2,"Remove","ba2076168c82588b1334791b8b29eee564d43dd7877e21b8e6d5f02518f49760"),
    ):
        il,_=exact_body(clr_pe,mono_audit,0x27,rid,name,"000212809c12809c12809c")
        digest(il,pin)
    # The event argument comes from a real Vector3 producer, not an arbitrary
    # same-width payload. The world getter's native behavior is a separate boundary.
    transform=exact_method(t,0x35c,0x956,"get_transform","2000120d")
    center=exact_method(t,0x9d2,0x3b1f,"get_center","20001121")
    position=at(t,"MemberRef",0x170)
    need(transform.Rva and not transform.Flags.mdStatic and center.Rva and not center.Flags.mdStatic and
         str(position.Name)=="get_position" and blob(position.Signature).hex()=="20001121" and
         table_name(position.Class)=="TypeRef" and position.Class.row is at(t,"TypeRef",3),
         "revive_event_typed_position_provenance_unverified")
    engine,transform_type,scope=md.resolve_ref(t,position.Class.row)
    need(scope=="UnityEngine.CoreModule" and transform_type is at(engine,"TypeDef",0xe9)
         and type_name(transform_type)=="UnityEngine.Transform",
         "revive_event_position_module_scope_unverified")
    dispatch={}
    for method,spec in DISPATCH.items():
        name,field,first,second,invoke,_,clear,pin=spec
        il,_=exact_body(pe,game,EFFECT&0xffffff,method&0xffffff,name,"200001")
        digest(il,pin)
        dispatch[method]={"field":field,"first_read":first,"reload":second,"invoke":invoke,
                          "explicit_clear":clear,"argument":dispatch_flow(il,spec)}
    return {"owner":EFFECT,"delegate":DELEGATE,"invoke":INVOKE,"cas":CAS,"native_cas":NATIVE_CAS,
            "slots":result,"direct_uses":raw_accesses(pe),"dispatch":dispatch,
            "covers_field_layout":False,"covers_event_execution":False}
