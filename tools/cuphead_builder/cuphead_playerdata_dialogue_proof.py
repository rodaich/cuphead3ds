"""Scope and gate the original PlayerData constructor's dialogue dependency."""

try:
    from .cuphead_arm11_aot import coin_body_digest
    from .cuphead_collision_layout import blob, identity, rows, table_name, type_name
    from .cuphead_transform_list_proof import CLR, at, check_opcodes, exact_body, same_assembly
except ImportError:
    from cuphead_arm11_aot import coin_body_digest
    from cuphead_collision_layout import blob, identity, rows, table_name, type_name
    from cuphead_transform_list_proof import CLR, at, check_opcodes, exact_body, same_assembly


class DialogueProofError(ValueError):
    pass


def need(ok, label):
    if not ok:
        raise DialogueProofError(label)


PLAYER, STRING, DIALOGUER, DATA_MANAGER = 0x40b, 0x1c, 0xb57, 0xb6b
CTOR, CCTOR = 0xe82, 0xedc
CACHE, STATE, STRING_EMPTY = 0x040017ba, 0x040017e2, 0x0a00000e
STRING_TEST, INITIALIZE, STATE_READ = 0x0a000488, 0x060045f7, 0x06004605


def check_ctor_tail(tail):
    check_opcodes(tail, "call ldsfld call brfalse call call stsfld ldarg.0 ldsfld stfld ret",
                  {0: 0x0a00018c, 1: CACHE, 2: STRING_TEST, 4: INITIALIZE,
                   5: STATE_READ, 6: CACHE, 8: CACHE, 9: STATE}, {3: 7})
    need(tail[0].offset == 0x92584 and tail[3].offset == 0x92593,
         "dialogue_wrong_constructor_offsets")


def field(tables, owner, token, name, sig, static):
    f=at(tables, "Field", token & 0xffffff)
    need(str(f.Name)==name and blob(f.Signature).hex()==sig and f.Flags.fdStatic==static
         and not f.Flags.fdLiteral and not f.Flags.fdHasFieldRVA
         and any(e.row is f for e in at(tables,"TypeDef",owner).FieldList),
         "dialogue_wrong_field")


def prove_playerdata_dialogue(md, game, mono_methods):
    gt=md.game.net.mdtables
    need(str(at(gt,"Assembly",1).Name)=="Assembly-CSharp", "dialogue_wrong_game_scope")
    path=md.directory/CLR
    need(path.is_file() and not path.is_symlink(), "dialogue_linked_clr_required")
    mono=md.load(path)
    mt=mono.net.mdtables
    assembly=at(mt,"Assembly",1)
    native_string=at(mt,"TypeDef",STRING)
    need(identity(assembly)[-1].hex()=="b77a5c561934e089"
         and type_name(native_string)=="System.String",
         "dialogue_wrong_signed_clr_string")
    for token,name,sig in ((STRING_TEST,"IsNullOrEmpty","0001020e"),(STRING_EMPTY,"Empty","060e")):
        m=at(gt,"MemberRef",token & 0xffffff)
        need(str(m.Name)==name and blob(m.Signature).hex()==sig and table_name(m.Class)=="TypeRef"
             and type_name(m.Class.row)=="System.String"
             and same_assembly(m.Class.row.ResolutionScope,assembly,"mscorlib"),
             "dialogue_wrong_string_member")

    field(mt,STRING,0x04000028,"length","0608",False)
    field(gt,PLAYER,CACHE,"emptyDialoguerState","060e",True)
    field(gt,PLAYER,STATE,"dialoguerState","060e",False)
    is_empty,_=exact_body(mono,mono_methods,STRING,0x229,"IsNullOrEmpty","0001020e",
                          "ldarg.0 brfalse ldarg.0 callvirt ldc.i4.0 ceq br.s ldc.i4.1 ret",
                          {3:0x0600025b},{1:7,6:8})
    exact_body(mono,mono_methods,STRING,0x25b,"get_Length","200008",
               "ldarg.0 ldfld ret",{1:0x04000028})
    ct,_=exact_body(md.game,game,PLAYER,CTOR,".ctor","200001")
    check_ctor_tail(ct[-11:])
    cct,_=exact_body(md.game,game,PLAYER,CCTOR,".cctor","000001")
    check_opcodes(cct[-9:], "ldsfld stsfld ldc.i4.0 stsfld ldc.i4.0 stsfld ldc.i4.0 stsfld ret",
                  {0:STRING_EMPTY,1:CACHE})
    need(type_name(at(gt,"TypeDef",DIALOGUER))=="Dialoguer"
         and type_name(at(gt,"TypeDef",DATA_MANAGER))=="DialoguerCore.DialoguerDataManager",
         "dialogue_wrong_manager_scope")
    init,_=exact_body(md.game,game,DIALOGUER,INITIALIZE&0xffffff,"Initialize","000001")
    check_opcodes(init[:6], "call brfalse ret newobj call call",
                  {0:0x060045f5,3:0x06004609,4:0x06004608,5:0x06004686},{1:3})
    check_opcodes(init[-3:], "ldc.i4.1 call ret",{1:0x060045f6})
    handlers=init[6:-3]
    need(len(handlers)==32,"dialogue_wrong_handler_count")
    for i in range(8):
        check_opcodes(handlers[4*i:4*i+4],"call ldftn newobj call",
                      {0:0x06004607,1:0x0600460d+3*i,2:0x06004665+4*i,3:0x0600464d+3*i})

    exact_body(md.game,game,DIALOGUER,STATE_READ&0xffffff,"GetGlobalVariablesState",
               "00000e","call ret",{0:0x06004687})
    exact_body(md.game,game,DATA_MANAGER,0x4686,"Initialize","000001",
               "ldstr call isinst ldfld stloc.0 ldloc.0 callvirt stsfld ret",
               {1:0x0a000612,2:0x02000b45,3:0x04004bf7,6:0x060045ca,7:0x04004c6a})
    exact_body(md.game,game,DATA_MANAGER,0x4687,"GetGlobalVariablesState","00000e",
               "ldtoken call newobj stloc.0 newobj stloc.1 ldloc.0 ldloc.1 ldsfld ldfld callvirt ldloc.1 callvirt ret",
               {0:0x02000b6f,1:0x0a000366,2:0x0a0004cc,4:0x0a000bbf,8:0x04004c6a,
                9:0x04004c70,10:0x0a0004ce,12:0x0a000427})
    need(cct[-9].offset==0x943a0 and cct[-8].offset==0x943a5, "dialogue_wrong_cctor_site")
    return {"ctor_digest":coin_body_digest(game[0x06000e82]),
            "cctor_digest":coin_body_digest(game[0x06000edc]),
            "constructor_callable":False,"signed_string_predicate_verified":True,
            "string_call_site":ct[-9].offset,"scoped_handler_count":len(handlers)//4,
            "requires_authored_resources":True,"requires_xml_serialization":True}
