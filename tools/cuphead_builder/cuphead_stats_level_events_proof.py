"""Authenticate the original closed Action attachments, not their execution."""
from hashlib import sha256

from .cuphead_collision_layout import blob, identity, rows, table_name, type_name
from .cuphead_levels_values_proof import signed_member
from .cuphead_transform_list_proof import GAME, at, exact_body, exact_method, same_assembly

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


def prove_archive(methods):
    for rid,name,digest,expected in FINGERPRINTS:
        record=methods[0x06000000|rid]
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
    return True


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
        exact_body(pe,methods,STATS,rid,name,"200001","ldarg.0 call ret",{1:0x0600428e})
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
    cas_sig="1001031e00101e001e00"
    signed_member(t,mono_image,refs[0],"System.Threading.Interlocked","CompareExchange",cas_sig)
    leaf=exact_method(mono,0x611,0x38c4,"CompareExchange",cas_sig)
    need(leaf.Flags.mdStatic and leaf.ImplFlags.miInternalCall and not leaf.Rva,"stats_level_event_cas_runtime")
    return {"verified_closed_action_subscriptions":2,"verified_symmetric_cleanup":2,
            "covers_levelinit_execution":False,"covers_callback_execution":False}
