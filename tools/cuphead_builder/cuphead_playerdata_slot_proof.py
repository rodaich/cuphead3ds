"""Authenticate original PlayerData slot access without loading any saves."""
from hashlib import sha256

try:
    from .cuphead_collision_layout import blob, rows, table_name, type_name
    from .cuphead_player_find_binding import checked_method
    from .cuphead_playerdata_save_index_proof import GAME, KEYS, OWNER, body, row, token
except ImportError:
    from cuphead_collision_layout import blob, rows, table_name, type_name
    from cuphead_player_find_binding import checked_method
    from cuphead_playerdata_save_index_proof import GAME, KEYS, OWNER, body, row, token

SLOT, INIT, UNLOAD = 0x06000e88, 0x06000e8b, 0x06000e98
CTOR, PUZZLE = 0x06000e82, 0x06000e89
SAVE_FILES, PUZZLE_ORDER = 0x040017be, 0x040017cf
RANGE_MEMBER = 0x0a000172
SLOT_OPS = (
    "ldsfld brfalse ldsfld ldlen conv.i4 ldsfld ldlen conv.i4 beq ldsfld ldlen conv.i4 newarr "
    "stsfld ldc.i4.0 stloc.0 br ldsfld ldloc.0 newobj stelem.ref ldloc.0 ldc.i4.1 add stloc.0 "
    "ldloc.0 ldsfld ldlen conv.i4 blt ldsfld ldarg.0 ldelem.ref ldfld brfalse ldsfld ldarg.0 "
    "ldelem.ref ldfld ldlen conv.i4 brtrue ldsfld ldarg.0 ldelem.ref callvirt ldsfld ldarg.0 "
    "ldelem.ref ret"
)
SLOT_BRANCHES = ((1,9),(8,30),(16,25),(29,17),(34,42),(41,46))
SLOT_OPERANDS = {
    **dict.fromkeys((0,2,13,17,30,35,42,46),SAVE_FILES),
    **dict.fromkeys((5,9,26),KEYS),
    **dict.fromkeys((33,38),PUZZLE_ORDER),
    12:OWNER, 19:CTOR, 45:PUZZLE,
}
BODY_HASHES = {
    CTOR:"7c46be68cc100660b0f2f0992206ed569b5ab837ab630a187101cb9f3b3a708c",
    PUZZLE:"7bea82199c1f3e60899ba3964bc8ad9df6c88f7b08374dc56fbea828d12fa934",
    INIT:"24a85c9abf9fd211f6f7372a565b87d5c0eb7d5ef661d9f7014acc4e0b64f6b6",
}


class SaveSlotProofError(ValueError):
    """Fixed reason codes only."""


def need(ok, reason):
    if not ok:
        raise SaveSlotProofError(reason)


def prove_slot_instructions(raw):
    need([i.opcode.name for i in raw]==SLOT_OPS.split() and raw[0].offset==0x92614,
         "save_slot_original_opcode_shape_changed")
    need(all(token(raw[i])==target for i,target in SLOT_OPERANDS.items()),
         "save_slot_original_operand_changed")
    need(all(raw[src].operand==raw[dst].offset for src,dst in SLOT_BRANCHES),
         "save_slot_original_branch_changed")
    return {
        "method":SLOT,"save_files_field":SAVE_FILES,"key_array_field":KEYS,
        "puzzle_order_field":PUZZLE_ORDER,"ctor":CTOR,"puzzle_init":PUZZLE,
        "save_files_reads":tuple(raw[i].offset for i in (0,2,17,30,35,42,46)),
        "key_array_reads":tuple(raw[i].offset for i in (5,9,26)),
        "save_files_publish":raw[13].offset,
        "new_typed_array":raw[12].offset,
        "new_element":raw[19].offset,
        "install_element":raw[20].offset,
        "puzzle_order_reads":tuple(raw[i].offset for i in (33,38)),
        "puzzle_init_call":raw[45].offset,
    }


def check_field(tables, owner, tok, name, sig, static, private, readonly):
    fld=row(tables,"Field",tok)
    f=fld.Flags
    need(str(fld.Name)==name and blob(fld.Signature).hex()==sig
         and f.fdStatic==static and f.fdPrivate==private and f.fdInitOnly==readonly
         and not f.fdLiteral and not f.fdHasFieldRVA and any(e.row is fld for e in owner.FieldList),
         "save_slot_original_field_identity_changed")


def prove_save_slot(md, tables, game):
    """Return scoped proof, never any save data or live initialization guarantee."""
    try:
        pe=md.game
        need(tables is pe.net.mdtables,"save_slot_wrong_raw_module")
        assemblies=rows(tables,"Assembly")
        need(len(assemblies)==1 and str(assemblies[0].Name)=="Assembly-CSharp",
             "save_slot_wrong_raw_module")
        owner=row(tables,"TypeDef",OWNER)
        check_field(tables,owner,SAVE_FILES,"_saveFiles","061d12902c",True,True,False)
        check_field(tables,owner,KEYS,"SAVE_FILE_KEYS","061d0e",True,True,True)
        check_field(tables,owner,PUZZLE_ORDER,"curseCharmPuzzleOrder","061d08",False,False,False)

        def load(tok,name,sig,static,locals_sig=""):
            method=checked_method(tables,OWNER,tok,"PlayerData",name,sig,static)
            raw=body(pe,game[tok],method,GAME,name,sig,locals_sig)
            if tok in BODY_HASHES:
                need(sha256(b"".join(i.get_bytes() for i in raw)).hexdigest()==BODY_HASHES[tok],
                     "save_slot_original_dependency_body_changed")
            return method,raw

        _, raw=load(SLOT,"GetDataForSlot","000112902c08",True,"070108")
        proof=prove_slot_instructions(raw)

        ctor,_=load(CTOR,".ctor","200001",False)
        need(ctor.Flags.mdSpecialName and ctor.Flags.mdRTSpecialName,
             "save_slot_original_constructor_changed")
        puzzle, code=load(PUZZLE,"CreateCursePuzzleVariables","200001",False,
                          "0704151205010815120501080808")
        need(puzzle.Flags.mdPrivate and not puzzle.Flags.mdVirtual and
             code[33].opcode.name=="stfld" and token(code[33])==PUZZLE_ORDER and
             code[40].opcode.name=="call" and token(code[40])==RANGE_MEMBER,
             "save_slot_original_puzzle_init_changed")

        member=row(tables,"MemberRef",RANGE_MEMBER)
        need(str(member.Name)=="Range" and blob(member.Signature).hex()=="0002080808"
             and table_name(member.Class)=="TypeRef" and type_name(member.Class.row)=="UnityEngine.Random",
             "save_slot_original_rng_overload_changed")
        core, random, module=md.resolve_ref(tables,member.Class.row)
        target=row(core,"MethodDef",0x06000b40)
        need(module=="UnityEngine.CoreModule" and str(target.Name)=="Range"
             and blob(target.Signature).hex()=="0002080808" and target.Flags.mdStatic
             and any(e.row is target for e in random.MethodList),
             "save_slot_original_rng_link_changed")

        _, init=load(INIT,"Init","000101129034",True,"070108")
        _, unload=load(UNLOAD,"Unload","000001",True)
        need(tuple(i.opcode.name for i in init[:5])==("ldsfld","ldlen","conv.i4","newarr","stsfld")
             and token(init[0])==KEYS and token(init[3])==OWNER and token(init[4])==SAVE_FILES
             and tuple(i.opcode.name for i in unload)==("ldnull","stsfld","ret") and token(unload[1])==SAVE_FILES,
             "save_slot_original_other_writers_changed")
        return {**proof,"original_playerdata_slot_verified":True,
                "init_writer":(INIT,init[4].offset),"unload_writer":(UNLOAD,unload[1].offset),
                "covers_save_loading":False,"covers_rng_runtime":False}
    except SaveSlotProofError:
        raise
    except Exception:
        raise SaveSlotProofError("save_slot_original_metadata_unavailable") from None
