"""Authenticate the exact original PlayerData gameplay draw, not an RNG implementation."""
try:
    from .cuphead_collision_layout import blob, rows, table_name, type_name
    from .cuphead_player_find_binding import CORE, GAME, checked_body, checked_method, get
    from .cuphead_playerdata_list_proof import prove_puzzle_sites
    from .cuphead_transform_list_proof import exact_body
except ImportError:
    from cuphead_collision_layout import blob, rows, table_name, type_name
    from cuphead_player_find_binding import CORE, GAME, checked_body, checked_method, get
    from cuphead_playerdata_list_proof import prove_puzzle_sites
    from cuphead_transform_list_proof import exact_body

PUZZLE_CALLER, PUZZLE_SITE = 0x06000E89, 0x92708
RANGE_MEMBER, ENGINE_WRAPPER, ENGINE_DRAW = 0x0A000172, 0x06000B40, 0x06000B41
RANDOM_OWNER, STATE_OWNER = 0x02000091, 0x02000092
RANGE_SIGNATURE = "0002080808"
LOOP = ("ldc.i4.0 ldloc.0 callvirt call stloc.2 ldarg.0 ldfld ldloc.3 ldloc.0 ldloc.2 callvirt "
        "stelem.i4 ldloc.0 ldloc.0 ldloc.2 callvirt callvirt pop ldloc.3 ldc.i4.1 add stloc.3 "
        "ldloc.3 ldarg.0 ldfld ldlen conv.i4 blt ret").split()
TOKEN_POSITIONS = {32:0x01000090,33:0x040017cf,39:0x0a000185,40:RANGE_MEMBER,43:0x040017cf,
                   47:0x0a000186,52:0x0a000186,53:0x0a00024f,61:0x040017cf}

class PuzzleRandomProofError(ValueError):
    pass

def need(ok,label):
    if not ok:
        raise PuzzleRandomProofError(label)

def verify_call_flow(raw):
    """Exact original one-draw loop, preserving alias/mutation/iteration order."""
    prove_puzzle_sites(raw)
    need(raw[40].offset==PUZZLE_SITE and [i.opcode.name for i in raw[37:]]==LOOP
         and " ".join(i.opcode.name for i in raw[26:37])==
         "ldloc.1 stloc.0 ldc.i4.0 stloc.2 ldarg.0 ldc.i4.3 newarr stfld ldc.i4.0 stloc.3 br"
         and raw[36].operand==raw[59].offset and raw[64].operand==raw[37].offset
         and all(getattr(raw[n].operand,"value",None)==tok for n,tok in TOKEN_POSITIONS.items()),
         "puzzle_random_wrong_loop_or_range")

def prove_original_puzzle_random(md, game_methods, core_methods):
    """Return fixed metadata facts only. No seed, state transition or values."""
    tables=md.game.net.mdtables
    caller=game_methods[PUZZLE_CALLER]
    need(caller["assembly"]==GAME and caller["is_static"] is False
         and caller.get("local_signature_hex")=="0704151205010815120501080808",
         "puzzle_random_wrong_original_receiver")
    raw,_=exact_body(md.game,game_methods,0x40b,PUZZLE_CALLER&0xffffff,
                     "CreateCursePuzzleVariables","200001")
    verify_call_flow(raw)
    ref=get(rows(tables,"MemberRef"),RANGE_MEMBER)
    need(str(ref.Name)=="Range" and blob(ref.Signature).hex()==RANGE_SIGNATURE
         and table_name(ref.Class)=="TypeRef" and type_name(ref.Class.row)=="UnityEngine.Random",
         "puzzle_random_wrong_member")
    engine,owner,library=md.resolve_ref(tables,ref.Class.row)
    need(library=="UnityEngine.CoreModule" and owner is get(rows(engine,"TypeDef"),RANDOM_OWNER),
         "puzzle_random_wrong_scope")
    module=md.load(md.directory/CORE)
    need(module.net.mdtables is engine,"puzzle_random_wrong_core_image")
    wrapper=checked_method(engine,RANDOM_OWNER,ENGINE_WRAPPER,"UnityEngine.Random","Range",RANGE_SIGNATURE,True)
    wrapper_ops=checked_body(module,wrapper,core_methods[ENGINE_WRAPPER],RANGE_SIGNATURE,"Range",
                             CORE,"070108",{3:ENGINE_DRAW})
    need(tuple(x["opcode"] for x in wrapper_ops)==
         ("nop","ldarg.0","ldarg.1","call","stloc.0","br","ldloc.0","ret")
         and wrapper_ops[5].get("operand")==wrapper_ops[6]["offset"],"puzzle_random_bad_forwarder")
    for method,name,sig in ((ENGINE_DRAW,"RandomRangeInt",RANGE_SIGNATURE),
                            (0x06000b3a,"InitState","00010108"),
                            (0x06000b3d,"INTERNAL_get_state","00010110118248"),
                            (0x06000b3e,"INTERNAL_set_state","00010110118248")):
        entry=checked_method(engine,RANDOM_OWNER,method,"UnityEngine.Random",name,sig,True)
        need(not entry.Rva and entry.ImplFlags.miInternalCall,"puzzle_random_expected_native_operation")
    state=get(rows(engine,"TypeDef"),STATE_OWNER)
    need(str(state.TypeName)=="State" and table_name(state.Extends)=="TypeRef"
         and type_name(state.Extends.row)=="System.ValueType"
         and any(link.NestedClass.row is state and link.EnclosingClass.row is owner
                 for link in rows(engine,"NestedClass")) and len(state.FieldList)==4,
         "puzzle_random_wrong_state_type")
    for i,edge in enumerate(state.FieldList):
        field=edge.row
        need(field is get(rows(engine,"Field"),0x04000148+i) and str(field.Name)==f"s{i}"
             and blob(field.Signature).hex()=="0608" and not field.Flags.fdStatic and field.Flags.fdPrivate,
             "puzzle_random_wrong_state_word")
    return {"caller":PUZZLE_CALLER,"callsite":PUZZLE_SITE,"member":RANGE_MEMBER,
            "wrapper":ENGINE_WRAPPER,"native_draw":ENGINE_DRAW,"draw_count":3,
            "min_inclusive":0,"max_exclusive":"current_closed_int32_list_size",
            "state_word_count":4,"covers_native_state_transitions":False}
