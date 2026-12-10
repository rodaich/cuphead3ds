"""Prove the scoped original LevelInit OnDeath delegate, without invoking it."""
try:
    from .cuphead_collision_layout import blob, identity, rows, table_name, type_name
    from .cuphead_player_levelinit_proof import CONTROLLER, DECLARATION as LEVEL_INIT, ROUTES
    from .cuphead_playerinput_layout import prove_local_enum_i4
    from .cuphead_transform_list_proof import CLR, GAME, at, exact_body, exact_method
except ImportError:
    from cuphead_collision_layout import blob, identity, rows, table_name, type_name
    from cuphead_player_levelinit_proof import CONTROLLER, DECLARATION as LEVEL_INIT, ROUTES
    from cuphead_playerinput_layout import prove_local_enum_i4
    from cuphead_transform_list_proof import CLR, GAME, at, exact_body, exact_method

DEATH, DELEGATE, CTOR, INVOKE = 0x06003B35, 0x02000ADA, 0x06004307, 0x06004308
STATS, GET_STATS, ADD = 0x02000AD3, 0x06003B11, 0x060042BD
SITES = (0x2121D4, 0x2121DA, 0x2121DF)
SIGNATURE = "20010111ab20"


class PlayerDeathSlotError(ValueError):
    pass


def need(ok, label):
    if not ok:
        raise PlayerDeathSlotError(label)


def exact_tail(code):
    expected = (
        (0x2121CC, "ldarg.0", "02"), (0x2121CD, "call", "28113b0006"),
        (0x2121D2, "ldarg.0", "02"), (0x2121D3, "dup", "25"),
        (SITES[0], "ldvirtftn", "fe07353b0006"), (SITES[1], "newobj", "7307430006"),
        (SITES[2], "callvirt", "6fbd420006"), (0x2121E4, "ret", "2a"),
    )
    need(tuple((i.offset,i.opcode.name,i.get_bytes().hex()) for i in code[-8:])==expected,
         "player_death_delegate_tail_unverified")
    need(tuple(getattr(code[i].operand,"value",None) for i in (-7,-4,-3,-2))==
         (GET_STATS,DEATH,CTOR,ADD),"player_death_delegate_operands_unverified")
    # No branch may enter after the tail's initial receiver push.
    mid={offset for offset,_,_ in expected[1:]}
    for ins in code[:-8]:
        if ins.opcode.name=="switch":
            need(not mid.intersection(ins.operand),"player_death_delegate_branch_entry")
        elif ins.opcode.name.startswith(("br","beq","bne","bge","bgt","ble","blt","leave")):
            need(ins.operand not in mid,"player_death_delegate_branch_entry")


def concrete_body(m):
    return (m.Rva and not m.Flags.mdAbstract and not m.Flags.mdPinvokeImpl
            and m.ImplFlags.miIL and m.ImplFlags.miManaged and not m.ImplFlags.miInternalCall)


def pick_slot(parent, parent_is_final, candidate):
    if candidate is None or not candidate.Flags.mdVirtual or candidate.Flags.mdNewSlot:
        # Nonvirtual and valid newslot hides don't affect calls through the base MethodDef.
        if candidate is not None:
            f=candidate.Flags
            need((not f.mdVirtual and not f.mdFinal and not f.mdAbstract) or
                 (f.mdVirtual and f.mdNewSlot and not f.mdReuseSlot and not f.mdStatic),
                 "player_death_slot_invalid_hiding_flags")
        return parent
    f=candidate.Flags
    need(not parent_is_final and f.mdReuseSlot and not f.mdStatic and f.mdFamily and concrete_body(candidate),
         "player_death_slot_invalid_override")
    return candidate


def derive_slots(tables):
    base=at(tables,"TypeDef",CONTROLLER&0xffffff)
    slots=rows(tables,"MethodDef")
    token_by_id={id(m):0x06000000|i for i,m in enumerate(slots,1)}
    declaration=exact_method(tables,CONTROLLER&0xffffff,DEATH&0xffffff,"OnDeath",SIGNATURE)
    f=declaration.Flags
    need(type_name(base)=="AbstractPlayerController" and f.mdVirtual and f.mdFamily and
         f.mdNewSlot and not f.mdReuseSlot and not f.mdStatic and concrete_body(declaration),
         "player_death_slot_base_unverified")
    result, owners={},{id(base)}
    for typ,(name,_,_) in ROUTES.items():
        cls=at(tables,"TypeDef",typ&0xffffff)
        need(type_name(cls)==name and not cls.Flags.tdAbstract and
             table_name(cls.Extends)=="TypeDef" and cls.Extends.row is base,
             "player_death_slot_receiver_unverified")
        owners.add(id(cls))
        candidates=[e.row for e in cls.MethodList if str(e.row.Name)=="OnDeath" and
                    blob(e.row.Signature).hex()==SIGNATURE]
        need(len(candidates)<=1,"player_death_slot_ambiguous_override")
        chosen=pick_slot(declaration,f.mdFinal,candidates[0] if candidates else None)
        need(id(chosen) in token_by_id,"player_death_slot_unowned_implementation")
        result[typ]=token_by_id[id(chosen)]
    active=set(result.values())|{DEATH}
    for impl in rows(tables,"MethodImpl"):
        if id(impl.Class.row) not in owners:
            continue
        for link in (impl.MethodDeclaration, impl.MethodBody):
            method=getattr(link,"row",None)
            need(method is not None and table_name(link) in ("MethodDef","MemberRef"),
                 "player_death_slot_unresolved_methodimpl")
            need(token_by_id.get(id(method)) not in active and not
                 (str(method.Name)=="OnDeath" and blob(method.Signature).hex()==SIGNATURE),
                 "player_death_slot_explicit_methodimpl")
    return result


def prove_player_death_slot(md, game):
    tables=md.game.net.mdtables
    assemblies=rows(tables,"Assembly")
    need(len(assemblies)==1 and str(assemblies[0].Name)=="Assembly-CSharp"
         and game[LEVEL_INIT]["assembly"]==GAME,"player_death_wrong_game")
    source,_=exact_body(md.game,game,CONTROLLER&0xffffff,LEVEL_INIT&0xffffff,"LevelInit",SIGNATURE)
    exact_tail(source)
    prove_local_enum_i4(md,rows(tables,"TypeDef"),0x2b20)
    matcher=derive_slots(tables)
    for target in {DEATH,*matcher.values()}:
        row=game.get(target,{})
        owner=int(row.get("declaring_type_token","0"),16)
        need(owner==CONTROLLER or matcher.get(owner)==target,"player_death_override_audit_owner_unverified")
        exact_body(md.game,game,owner&0xffffff,target&0xffffff,"OnDeath",SIGNATURE)
    delegate=at(tables,"TypeDef",DELEGATE&0xffffff)
    scope=delegate.Extends
    need(type_name(delegate)=="OnPlayerDeathHandler" and delegate.Flags.tdSealed and
         table_name(scope)=="TypeRef" and type_name(scope.row)=="System.MulticastDelegate",
         "player_death_delegate_type_unverified")
    ref=scope.row.ResolutionScope
    clr=md.load(md.directory/CLR).net.mdtables
    need(table_name(ref)=="AssemblyRef" and str(ref.row.Name)=="mscorlib" and
         identity(ref.row)[-1]==bytes.fromhex("b77a5c561934e089") and
         len(rows(clr,"Assembly"))==1 and identity(ref.row)==identity(rows(clr,"Assembly")[0]) and
         sum(type_name(d)=="System.MulticastDelegate" for d in rows(clr,"TypeDef"))==1,
         "player_death_delegate_clr_scope_unverified")
    for method,title,sig,virtual in ((CTOR,".ctor","2002011c18",False),(INVOKE,"Invoke",SIGNATURE,True)):
        m=exact_method(tables,DELEGATE&0xffffff,method&0xffffff,title,sig)
        need(not m.Rva and m.ImplFlags.miRuntime and m.ImplFlags.miManaged and not m.ImplFlags.miInternalCall
             and not m.Flags.mdStatic and m.Flags.mdPublic and m.Flags.mdVirtual==virtual and
             bool(m.Flags.mdRTSpecialName)==(method==CTOR),"player_death_delegate_method_unverified")
    getter=exact_method(tables,CONTROLLER&0xffffff,GET_STATS&0xffffff,"get_stats","200012ab4c")
    add=exact_method(tables,STATS&0xffffff,ADD&0xffffff,"add_OnPlayerDeathEvent","20010112ab68")
    exact_body(md.game,game,STATS&0xffffff,ADD&0xffffff,"add_OnPlayerDeathEvent","20010112ab68")
    need(type_name(at(tables,"TypeDef",STATS&0xffffff))=="PlayerStatsManager" and
         not getter.Flags.mdStatic and not getter.Flags.mdVirtual and concrete_body(getter) and
         add.Flags.mdPublic and add.Flags.mdSpecialName and not add.Flags.mdVirtual and
         not add.Flags.mdStatic and concrete_body(add),"player_death_event_accessors_unverified")
    return {"caller":LEVEL_INIT,"sites":SITES,"declaration":DEATH,"targets":matcher,"delegate":DELEGATE,
            "ctor":CTOR,"invoke":INVOKE,"event_add":ADD,"signature_hex":SIGNATURE,
            "covers_event_slot_runtime":False,"covers_callback_execution":False}
