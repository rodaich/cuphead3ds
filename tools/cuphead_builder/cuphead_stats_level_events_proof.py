"""Authenticate the original closed Action attachments, not their execution."""
from hashlib import sha256

from .cuphead_collision_layout import blob, identity, rows, table_name, type_name
from .cuphead_levels_values_proof import exact_body_with_eh, signed_member
from .cuphead_player_mugman_flag_proof import all_direct_uses
from .cuphead_transform_list_proof import GAME, at, check_opcodes, exact_body, exact_method, same_assembly

STATS, LEVEL = 0xad3, 0x491
STATS_INIT, STATS_DESTROY = 0x42c8, 0x42c9
ATTACH = {0:0x06001269,2:0x060042cd,3:0x0a000151,4:0x060012dc,
          5:0x06001269,7:0x060042ce,8:0x0a000151,9:0x060012e0}
DETACH = {6:0x06001269,8:0x060042cd,9:0x0a000151,10:0x060012dd,
          11:0x06001269,13:0x060042ce,14:0x0a000151,15:0x060012e1}
EVENTS = (
    ("OnWinEvent",0x1c23,0x12dc,0x12dd,
     "63996b161b0bfe8ca9c4534856778c0214566ed3e3e8c7acd8a29216befa2308",
     "5cb509152929623b36f6e1cdf7254e69598763a29db74ee326b946a058093a1c"),
    ("OnLoseEvent",0x1c25,0x12e0,0x12e1,
     "8ea41a307feba475295562e03b63385dfb4d100e99090fa32191e30316b82d25",
     "e3d4806377e4d0b515636ea8306aae56c700e28f47865f9ac97ba88bdb30f3b4"),
)
ACCESSOR = ("ldarg.0 ldfld stloc.0 ldloc.0 stloc.1 ldarg.0 ldflda ldloc.1 "
            "ldarg.1 call castclass ldloc.0 call stloc.0 ldloc.0 ldloc.1 bne.un ret")
FINGERPRINTS = (
    (STATS_INIT,"LevelInit","386134af5093b0ed816bcbe4703e32c57706b6e63581f500c857ee8b0ffd4a76",ATTACH),
    (STATS_DESTROY,"OnDestroy","d05f931f9028b38a02f47ad223a492734c3cb55ff6f3fd3f8a7051e534a692a3",DETACH),
)


class StatsLevelEventsError(ValueError):
    pass


def need(ok, label):
    if not ok:
        raise StatsLevelEventsError(label)


def verify_event_caller(token,record):
    rid,name,digest,expected=next(row for row in FINGERPRINTS if (0x06000000|row[0])==token)
    ins=record["instructions"]
    need(tuple(record.get(k) for k in ("assembly","declaring_type_token","name","signature_hex","exception_handlers"))
         ==(GAME,"0x02000ad3",name,"200001",[]) and
         sha256(bytes.fromhex("".join(x["bytes"] for x in ins))).hexdigest()==digest,
         "stats_level_event_caller_changed")
    for i,token in expected.items():
        op=ins[i].get("operand") or {}
        want={0x06:"MethodDef",0x0a:"MemberRef"}[token>>24]
        need((op.get("table"),op.get("rid"))==(want,token&0xffffff),"stats_level_event_operand_changed")
    need(all(tuple(ins[i]["operand"].get(k) for k in ("signature_hex","scope_assembly","scope_public_key_token"))
             ==("2002011c18","System.Core","b77a5c561934e089")
             for i,t in expected.items() if t==0x0a000151),"stats_level_event_action_scope")


def prove_archive(methods):
    for rid,_,_,_ in FINGERPRINTS:
        token=0x06000000|rid
        verify_event_caller(token,methods[token])
    for rid in (0x42cd,0x42ce):
        callback=methods[0x06000000|rid]["instructions"]
        need(tuple((i["opcode"],i["bytes"]) for i in callback)==(
            ("ldc.i4.1","17"),("call","288e420006"),("ret","2a")),
            "stats_level_event_callback_original_body")
    return True


def prove_veggies_event_slots(layout,digest):
    """Validate the two exact typed offsets in the authenticated Root Pack ABI."""
    cap=layout.get("authoritative_component",{})
    owner,concrete,action="0x02000491","0x020002ed","0x01000002"
    base_bytes=layout.get("object_sizes",{}).get(owner)
    total=layout.get("object_sizes",{}).get(concrete)
    need(layout.get("assembly_sha256")==cap.get("assembly_sha256")==digest and
         cap.get("abi")=="cuphead-arm32-source-component-v1" and cap.get("assembly")==GAME and
         cap.get("class")=="VeggiesLevel" and cap.get("typedef_token")==int(concrete,16) and
         cap.get("inherits_verified_engine_monobehaviour") is True and
         layout.get("inherited_prefixes",{}).get(concrete)==owner and
         layout.get("external_types",{}).get(action)=="System.Action" and
         type(base_bytes) is int and type(total) is int and 8<=base_bytes<=total<=65532 and
         not (base_bytes|total)&3 and total==cap.get("instance_payload_bytes"),
         "stats_level_event_veggies_layout_scope")
    offsets=[]
    for name,rid,*_ in EVENTS:
        field=f"0x{0x04000000|rid:08x}"
        slot=layout.get("fields",{}).get(field,{})
        shape=layout.get("reference_slot_shapes",{}).get(field)
        off=slot.get("offset")
        need((slot.get("owner"),slot.get("owner_token"),slot.get("symbol"),
              slot.get("signature_hex"),slot.get("object_size"))==
             ("Level",owner,"Level::"+name,"061209",base_bytes) and
             shape=={"shape":"class","raw_type_token":action,"width":4} and
             type(off) is int and 0<=off<=base_bytes-4 and not off&3,
             "stats_level_event_veggies_field_scope")
        offsets.append(off)
    need(offsets[0]!=offsets[1],"stats_level_event_veggies_slots_alias")
    return int(concrete,16),total,*offsets


def prove(md,methods):
    prove_archive(methods)
    pe=md.game
    t=pe.net.mdtables
    a=at(t,"TypeRef",2)
    ctor=at(t,"MemberRef",0x151)
    sys=md.load(md.directory/"System.Core.dll").net.mdtables
    mono=md.load(md.directory/"mscorlib.dll").net.mdtables
    sys_image,mono_image=at(sys,"Assembly",1),at(mono,"Assembly",1)
    need(identity(sys_image)[-1]==identity(mono_image)[-1]==bytes.fromhex("b77a5c561934e089")
         and type_name(a)=="System.Action" and same_assembly(a.ResolutionScope,sys_image,"System.Core")
         and table_name(ctor.Class)=="TypeRef" and ctor.Class.row is a and str(ctor.Name)==".ctor"
         and blob(ctor.Signature).hex()=="2002011c18","stats_level_event_action_definition")
    action=at(sys,"TypeDef",0x5b)
    base=action.Extends
    need(type_name(action)=="System.Action" and action.Flags.tdSealed and table_name(base)=="TypeRef"
         and type_name(base.row)=="System.MulticastDelegate"
         and same_assembly(base.row.ResolutionScope,mono_image,"mscorlib"),"stats_level_event_action_base")
    for name,sig in ((".ctor","2002011c18"),("Invoke","200001")):
        selected=[r.row for r in action.MethodList if str(r.row.Name)==name]
        need(len(selected)==1 and blob(selected[0].Signature).hex()==sig and not selected[0].Flags.mdStatic
             and selected[0].ImplFlags.miRuntime and not selected[0].Rva,"stats_level_event_action_runtime")
    owner=at(t,"TypeDef",LEVEL)
    need(type_name(owner)=="Level" and type_name(at(t,"TypeDef",STATS))=="PlayerStatsManager",
         "stats_level_event_owner")
    for rid,name,_,edges in FINGERPRINTS:
        exact_body(pe,methods,STATS,rid,name,"200001",edges=edges)
    for rid,name in ((0x42cd,"OnWin"),(0x42ce,"OnLose")):
        m=exact_method(t,STATS,rid,name,"200001")
        need(not m.Flags.mdStatic and not m.Flags.mdVirtual,"stats_level_event_callback_kind")
        exact_body(pe,methods,STATS,rid,name,"200001","ldc.i4.1 call ret",{1:0x0600428e})
    setter=exact_method(t,STATS,0x428e,"set_GlobalInvincibility","00010102")
    state=at(t,"Field",0x48fd)
    need(setter.Flags.mdStatic and str(state.Name)=="<GlobalInvincibility>k__BackingField" and
         state.Flags.fdStatic and blob(state.Signature).hex()=="0602" and
         any(e.row is state for e in at(t,"TypeDef",STATS).FieldList),
         "stats_level_event_invincibility_storage")
    exact_body(pe,methods,STATS,0x428e,"set_GlobalInvincibility","00010102",
               "ldarg.0 stsfld ret",{1:0x040048fd})
    event_maps=[m for m in rows(t,"EventMap") if m.Parent.row is owner]
    need(len(event_maps)==1,"stats_level_event_map")
    for event,field,add,remove,ad,rd in EVENTS:
        f=at(t,"Field",field)
        matches=[r.row for r in event_maps[0].EventList if str(r.row.Name)==event]
        need(len(matches)==1 and table_name(matches[0].EventType)=="TypeRef" and matches[0].EventType.row is a
             and str(f.Name)==event and blob(f.Signature).hex()=="061209" and not f.Flags.fdStatic
             and any(e.row is f for e in owner.FieldList),"stats_level_event_field")
        associations=[m for m in rows(t,"MethodSemantics") if m.Association.row is matches[0]]
        need(len(associations)==2,"stats_level_event_association")
        for rid,flag,verb,member,expected in ((add,8,"add",0x35d,ad),(remove,16,"remove",0x394,rd)):
            name=f"{verb}_{event}"
            m=exact_method(t,LEVEL,rid,name,"2001011209")
            need(not m.Flags.mdStatic and not m.Flags.mdVirtual and m.Flags.mdSpecialName and
                 sum(x.Method.row is m and x.struct.Semantics==flag for x in associations)==1,
                 "stats_level_event_accessor")
            code,_=exact_body(pe,methods,LEVEL,rid,name,"2001011209",ACCESSOR,
                              {1:0x04000000|field,6:0x04000000|field,9:0x0a000000|member,
                               10:0x01000002,12:0x2b00002f},{16:3})
            need(sha256(b"".join(x.get_bytes() for x in code)).hexdigest()==expected,
                 "stats_level_event_accessor_body")
    for member,name in ((0x35d,"Combine"),(0x394,"Remove")):
        signed_member(t,mono_image,member,"System.Delegate",name,"0002127112711271")
    spec=at(t,"MethodSpec",0x2f)
    need(table_name(spec.Method)=="MemberRef" and blob(spec.Instantiation).hex()=="0a011209",
         "stats_level_event_cas_type")
    refs=[i for i,row in enumerate(rows(t,"MemberRef"),1) if row is spec.Method.row]
    need(len(refs)==1,"stats_level_event_cas_reference")
    cas_sig="1001031e00101e001e001e00"
    signed_member(t,mono_image,refs[0],"System.Threading.Interlocked","CompareExchange",cas_sig)
    leaf=exact_method(mono,0x611,0x38c4,"CompareExchange",cas_sig)
    need(leaf.Flags.mdStatic and leaf.ImplFlags.miInternalCall and not leaf.Rva,"stats_level_event_cas_runtime")
    return {"verified_closed_action_subscriptions":2,"verified_symmetric_cleanup":2,
            "covers_levelinit_execution":False,"covers_callback_execution":False}


INVINCIBILITY_FIELD=0x040048fd
INVINCIBILITY_GET=0x0600428d
INVINCIBILITY_SET=0x0600428e
INVINCIBILITY_NAME="<GlobalInvincibility>k__BackingField"
INVINCIBILITY_SITES={INVINCIBILITY_GET:((0x23c1ce,"ldsfld"),),
                     INVINCIBILITY_SET:((0x23c1d6,"stsfld"),)}


def verify_invincibility_accessor(token,record):
    write=token==INVINCIBILITY_SET
    name=("set_" if write else "get_")+"GlobalInvincibility"
    sig="00010102" if write else "000002"
    ins=record["instructions"]
    expected=(("ldarg.0","02"),("stsfld","80fd480004"),("ret","2a")) if write else (
              ("ldsfld","7efd480004"),("ret","2a"))
    need(token in INVINCIBILITY_SITES and
         tuple(record.get(k) for k in ("assembly","declaring_type_token","name","signature_hex",
                                       "is_static","exception_handlers"))==
         (GAME,"0x02000ad3",name,sig,True,[]) and
         tuple((i["opcode"],i["bytes"]) for i in ins)==expected,
         "stats_invincibility_accessor_body")
    i=ins[int(write)]
    op=i["operand"]
    need((i["offset"],i["opcode"])==INVINCIBILITY_SITES[token][0] and
         tuple(op.get(k) for k in ("kind","table","rid","declaring_type_token","symbol"))==
         ("metadata_token","Field",INVINCIBILITY_FIELD&0xffffff,"0x02000ad3",
          "PlayerStatsManager::"+INVINCIBILITY_NAME),
         "stats_invincibility_accessor_slot")


def prove_invincibility_layout(md,methods):
    pe=md.game
    tables=pe.net.mdtables
    owner=at(tables,"TypeDef",STATS)
    field=at(tables,"Field",INVINCIBILITY_FIELD&0xffffff)
    flags=field.Flags
    need(str(at(tables,"Assembly",1).Name)=="Assembly-CSharp" and
         type_name(owner)=="PlayerStatsManager" and sum(x.row is field for x in owner.FieldList)==1 and
         str(field.Name)==INVINCIBILITY_NAME and blob(field.Signature).hex()=="0602" and
         flags.fdStatic and flags.fdPrivate and not (flags.fdHasFieldRVA or flags.fdHasDefault or
                                                     flags.fdInitOnly or flags.fdLiteral),
         "stats_invincibility_static_bool")
    need(not any(str(m.row.Name)==".cctor" for m in owner.MethodList) and
         not any(str(m.Name)==INVINCIBILITY_NAME for m in rows(tables,"MemberRef")) and
         not any(x.Parent.row is field for x in rows(tables,"Constant")) and
         not any(x.Field.row is field for x in rows(tables,"FieldRva")),
         "stats_invincibility_unproved_initializer_or_alias")
    for token in INVINCIBILITY_SITES:
        record=methods[token]
        verify_invincibility_accessor(token,record)
        raw,_=exact_body(pe,methods,STATS,token&0xffffff,record["name"],record["signature_hex"],
                         "ldarg.0 stsfld ret" if token==INVINCIBILITY_SET else "ldsfld ret",
                         {int(token==INVINCIBILITY_SET):INVINCIBILITY_FIELD})
        need(any((i.offset,i.opcode.name)==INVINCIBILITY_SITES[token][0] for i in raw),
             "stats_invincibility_raw_slot")
    need(all_direct_uses(pe,tables,INVINCIBILITY_FIELD)==INVINCIBILITY_SITES,
         "stats_invincibility_extra_direct_field_use")
    return {"field":INVINCIBILITY_FIELD,"get":INVINCIBILITY_GET,"set":INVINCIBILITY_SET,
            "zero_initialized":True,"byte_width":1}


LEVEL_ACTION_INVOKERS={
    0x060012f1:("zHack_OnWin",304,0x4d18b,0x04001c23,
                "87c31f2e4bebd219ecef76e34c13d9d98bac42d2f719a4352db018b8f903b927"),
    0x060012f3:("_OnLose",6,0x4da9e,0x04001c25,
                "499669dd145dadb1ff40b4b1cbd39d2e30676277c44b99688f05d039ab6a5068"),
}


WIN_DISPATCH_FINALLY=(
    {"handler_type":"2","try_start":2408,"try_end":2484,"handler_start":2484,"handler_end":2498},
    {"handler_type":"2","try_start":2567,"try_end":2644,"handler_start":2644,"handler_end":2658},
)


def verify_level_action_dispatch(token,record):
    """Pin both original field loads and the exact branch past Invoke."""
    name,j,start,field,digest=LEVEL_ACTION_INVOKERS[token]
    code=record["instructions"]
    need(tuple(record.get(k) for k in ("assembly","declaring_type_token","type","name","signature_hex",
                                       "is_static","is_virtual","exception_handlers"))==
         (GAME,"0x02000491","Level",name,"200001",False,False,
          list(WIN_DISPATCH_FINALLY) if token==0x060012f1 else []) and
         sha256(bytes.fromhex("".join(i["bytes"] for i in code))).hexdigest()==digest,
         "stats_level_dispatch_original_caller")
    window=code[j:j+7]
    need(tuple(i["offset"] for i in window)==tuple(start+x for x in (0,1,6,11,12,17,22)) and
         [i["opcode"] for i in window[:6]]==["ldarg.0","ldfld","brfalse","ldarg.0","ldfld","callvirt"] and
         window[2]["operand"]==window[6]["offset"],
         "stats_level_dispatch_branch_or_order")
    field_name="OnWinEvent" if token==0x060012f1 else "OnLoseEvent"
    for i in (1,4):
        op=window[i]["operand"]
        need(tuple(op.get(k) for k in ("kind","table","rid","declaring_type_token","symbol"))==
             ("metadata_token","Field",field&0xffffff,"0x02000491","Level::"+field_name),
             "stats_level_dispatch_wrong_field")
    op=window[5]["operand"]
    need(tuple(op.get(k) for k in ("kind","table","rid","symbol","signature_hex",
                                   "scope_assembly","scope_public_key_token"))==
         ("metadata_token","MemberRef",0x3c4,"System.Action::Invoke","200001",
          "System.Core","b77a5c561934e089"),"stats_level_dispatch_wrong_invoke")
    return window[1]["offset"],window[4]["offset"],window[5]["offset"]


def prove_level_action_dispatch(md,methods):
    pe=md.game
    tables=pe.net.mdtables
    sys=md.load(md.directory/"System.Core.dll").net.mdtables
    sys_image=at(sys,"Assembly",1)
    need(identity(sys_image)[-1]==bytes.fromhex("b77a5c561934e089"),"stats_level_dispatch_unsigned_action")
    invoke=at(tables,"MemberRef",0x3c4)
    need(table_name(invoke.Class)=="TypeRef" and type_name(invoke.Class.row)=="System.Action" and
         str(invoke.Name)=="Invoke" and blob(invoke.Signature).hex()=="200001" and
         same_assembly(invoke.Class.row.ResolutionScope,sys_image,"System.Core"),
         "stats_level_dispatch_unlinked_action_invoke")
    sites={}
    for token,(name,j,_,field,_) in LEVEL_ACTION_INVOKERS.items():
        sites[token]=verify_level_action_dispatch(token,methods[token])
        if token==0x060012f1:
            raw=exact_body_with_eh(pe,methods,LEVEL,token&0xffffff,name,"200001")
        else:
            raw,_=exact_body(pe,methods,LEVEL,token&0xffffff,name,"200001")
        check_opcodes(raw,edges={j+1:field,j+4:field,j+5:0x0a0003c4},branches={j+2:j+6})
        need(raw[j+5].opcode.name=="callvirt","stats_level_dispatch_requires_null_checked_invoke")
    return {"sites":sites,"win_finally_clause_count":len(WIN_DISPATCH_FINALLY),
            "covers_runtime_event_execution":False}


def prove_veggies_loss_virtual(md,methods):
    """For this one concrete receiver, the original inherited slot is exact."""
    pe=md.game
    tables=pe.net.mdtables
    level,veggies=at(tables,"TypeDef",LEVEL),at(tables,"TypeDef",0x2ed)
    method=exact_method(tables,LEVEL,0x1302,"OnLose","200001")
    need(type_name(level)=="Level" and type_name(veggies)=="VeggiesLevel" and
         table_name(veggies.Extends)=="TypeDef" and veggies.Extends.row is level and
         not any(str(e.row.Name)=="OnLose" for e in veggies.MethodList) and
         not any(mi.Class.row is veggies or mi.Class.row is level for mi in rows(tables,"MethodImpl")) and
         method.Flags.mdVirtual and method.Flags.mdNewSlot and not method.Flags.mdStatic and
         not method.Flags.mdAbstract,"stats_level_loss_unproved_veggies_virtual")
    raw,_=exact_body(pe,methods,LEVEL,0x12f3,"_OnLose","200001",edges={5:0x06001302})
    need(raw[5].opcode.name=="callvirt" and raw[5].offset==0x4da99,
         "stats_level_loss_unproved_original_virtual_site")
    exact_body(pe,methods,LEVEL,0x1302,"OnLose","200001","ret")
    return {"receiver":0x020002ed,"target":0x06001302,"caller":0x060012f3,"site":0x4da99}
