"""Prove the original StartDead revival delegate targets, not their execution."""
try:
    from .cuphead_collision_layout import blob, rows, table_name, type_name
    from .cuphead_player_levelinit_proof import CONTROLLER, ROUTES
    from .cuphead_player_death_slot_proof import concrete_body, pick_slot
    from .cuphead_player_startdead_proof import METHOD, TYPE, check_prefix
    from .cuphead_player_death_factory_proof import signed_clr
    from .cuphead_transform_list_proof import GAME, at, exact_body, exact_method
except ImportError:
    from cuphead_collision_layout import blob, rows, table_name, type_name
    from cuphead_player_levelinit_proof import CONTROLLER, ROUTES
    from cuphead_player_death_slot_proof import concrete_body, pick_slot
    from cuphead_player_startdead_proof import METHOD, TYPE, check_prefix
    from cuphead_player_death_factory_proof import signed_clr
    from cuphead_transform_list_proof import GAME, at, exact_body, exact_method

PRE, REVIVE = 0x06003B37,0x06003B3A
CTOR,INVOKE,DELEGATE=0x06003B3C,0x06003B3D,0x020009D3
ADD_PRE,ADD_REVIVE=0x06003CAD,0x06003CAF
SIG="2001011121"
EFFECT=0x02000A09


class ReviveSlotProofError(ValueError):
    pass


def need(ok,tag):
    if not ok:
        raise ReviveSlotProofError(tag)


def token(i):
    return getattr(i.operand,"value",None)


TAIL=(
    (0x21d254,"callvirt",0x06003CAB),(0x21d259,"stloc.1",None),
    (0x21d25a,"ldloc.1",None),(0x21d25b,"ldarg.0",None),(0x21d25c,"dup",None),
    (0x21d25d,"ldvirtftn",PRE),(0x21d263,"newobj",CTOR),(0x21d268,"callvirt",ADD_PRE),
    (0x21d26d,"ldloc.1",None),(0x21d26e,"ldarg.0",None),(0x21d26f,"dup",None),
    (0x21d270,"ldvirtftn",REVIVE),(0x21d276,"newobj",CTOR),(0x21d27b,"callvirt",ADD_REVIVE),
    (0x21d280,"ret",None),
)


def exact_tail(raw):
    need(tuple((i.offset,i.opcode.name,token(i)) for i in raw[-len(TAIL):])==TAIL,
         "player_revive_delegate_tail_unverified")


def derive(md,t,game,declaration,name):
    all_methods=rows(t,"MethodDef")
    ids={id(m):0x06000000|i for i,m in enumerate(all_methods,1)}
    base=at(t,"TypeDef",CONTROLLER&0xffffff)
    m=exact_method(t,CONTROLLER&0xffffff,declaration&0xffffff,name,SIG)
    f=m.Flags
    need(type_name(base)=="AbstractPlayerController" and f.mdVirtual and f.mdFamily and
         f.mdNewSlot and not f.mdReuseSlot and not f.mdStatic and concrete_body(m),
         "player_revive_base_slot_unverified")
    by_receiver={}
    owners={id(base)}
    for receiver,(title,_,_) in ROUTES.items():
        row=at(t,"TypeDef",receiver&0xffffff)
        need(type_name(row)==title and not row.Flags.tdAbstract and
             table_name(row.Extends)=="TypeDef" and row.Extends.row is base,
             "player_revive_receiver_hierarchy_unverified")
        owners.add(id(row))
        options=[e.row for e in row.MethodList if str(e.row.Name)==name and blob(e.row.Signature).hex()==SIG]
        need(len(options)<=1,"player_revive_ambiguous_override")
        chosen=pick_slot(m,f.mdFinal,options[0] if options else None)
        mid=ids.get(id(chosen))
        need(mid is not None,"player_revive_unresolved_override")
        owner=CONTROLLER if chosen is m else receiver
        code,_=exact_body(md.game,game,owner&0xffffff,mid&0xffffff,name,SIG)
        need(bool(code),"player_revive_empty_dispatch_body")
        by_receiver[receiver]=mid
    for impl in rows(t,"MethodImpl"):
        if id(impl.Class.row) not in owners:
            continue
        for target in (impl.MethodDeclaration,impl.MethodBody):
            member=getattr(target,"row",None)
            need(member is not None and table_name(target) in ("MethodDef","MemberRef") and
                 ids.get(id(member)) not in {declaration,*by_receiver.values()} and
                 (str(member.Name),blob(member.Signature).hex())!=(name,SIG),
                 "player_revive_possible_explicit_redirect")
    return by_receiver


def prove_player_revive_slots(md,game):
    t=md.game.net.mdtables
    need(len(rows(t,"Assembly"))==1 and str(rows(t,"Assembly")[0].Name)=="Assembly-CSharp" and
         game[METHOD]["assembly"]==GAME,"player_revive_wrong_original_game")
    caller,_=exact_body(md.game,game,TYPE&0xffffff,METHOD&0xffffff,"StartDead","200001")
    check_prefix(caller)
    exact_tail(caller)
    delegate=at(t,"TypeDef",DELEGATE&0xffffff)
    need(type_name(delegate)=="OnReviveHandler" and delegate.Flags.tdSealed and
         table_name(delegate.Extends)=="TypeRef" and type_name(delegate.Extends.row)=="System.MulticastDelegate",
         "player_revive_wrong_delegate_type")
    signed_clr(md,delegate.Extends.row,"System.MulticastDelegate")
    for rid,name,sig,is_virtual in ((CTOR,".ctor","2002011c18",False),(INVOKE,"Invoke",SIG,True)):
        target=exact_method(t,DELEGATE&0xffffff,rid&0xffffff,name,sig)
        need(not target.Rva and target.ImplFlags.miRuntime and target.ImplFlags.miManaged and
             not target.Flags.mdStatic and target.Flags.mdPublic and
             target.Flags.mdVirtual==is_virtual and bool(target.Flags.mdRTSpecialName)==(rid==CTOR),
             "player_revive_wrong_delegate_clr_abi")
    core,vector,scope=md.resolve_ref(t,at(t,"TypeRef",8))
    need(scope=="UnityEngine.CoreModule" and type_name(vector)=="UnityEngine.Vector3" and
         vector is at(core,"TypeDef",0x70) and md.value_layout(core,vector)==(12,4,(),((0,4),(4,4),(8,4))),
         "player_revive_wrong_vector_abi")
    need(type_name(at(t,"TypeDef",EFFECT&0xffffff))=="PlayerDeathEffect","player_revive_wrong_event_owner")
    for target,name in ((ADD_PRE,"add_OnPreReviveEvent"),(ADD_REVIVE,"add_OnReviveEvent")):
        m=exact_method(t,EFFECT&0xffffff,target&0xffffff,name,"20010112a74c")
        exact_body(md.game,game,EFFECT&0xffffff,target&0xffffff,name,"20010112a74c")
        need(m.Flags.mdPublic and m.Flags.mdSpecialName and not m.Flags.mdStatic and not m.Flags.mdVirtual
             and concrete_body(m),"player_revive_wrong_event_accessor")
    return {"caller":METHOD,"effect":EFFECT,"delegate":DELEGATE,"ctor":CTOR,"invoke":INVOKE,
            "signature_hex":SIG,"sites":{PRE:(0x21d25d,0x21d263,0x21d268),REVIVE:(0x21d270,0x21d276,0x21d27b)},
            "event_add":{PRE:ADD_PRE,REVIVE:ADD_REVIVE},
            "targets":{PRE:derive(md,t,game,PRE,"OnPreRevive"),REVIVE:derive(md,t,game,REVIVE,"OnRevive")},
            "covers_event_slot_runtime":False,"covers_callback_execution":False}
