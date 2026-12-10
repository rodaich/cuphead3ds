"""Authenticate original factory LevelInit dispatch for the only cloned receiver types."""
from pathlib import Path

try:
    from .cuphead_collision_layout import Metadata, blob, rows, table_name, type_name
    from .cuphead_playerinput_layout import prove_local_enum_i4
    from .cuphead_player_find_binding import (
        CONTROLLER, FACTORY, GAME, PlayerFindProofError, checked_body, checked_method, get, need,
    )
except ImportError:
    from cuphead_collision_layout import Metadata, blob, rows, table_name, type_name
    from cuphead_playerinput_layout import prove_local_enum_i4
    from cuphead_player_find_binding import (
        CONTROLLER, FACTORY, GAME, PlayerFindProofError, checked_body, checked_method, get, need,
    )

OFFSET = 0x211CF3
DECLARATION = 0x06003B31
SIGNATURE = "20010111ab20"
FACTORY_SIGNATURE = "000312a74811ab20112d11ab40"
FACTORY_LOCALS = "070112a748"
ROUTES = {
    0x02000A1D: ("LevelPlayerController", 0x06003D63, 0x2B000282),
    0x02000A99: ("PlanePlayerController", 0x06004102, 0x2B000283),
    0x020009DD: ("ArcadePlayerController", 0x06003B8F, 0x2B000284),
}
OPS = ("ldarg.2", "switch", "br", "call", "ldfld", "ldfld", "call", "stloc.0", "br",
       "call", "ldfld", "ldfld", "call", "stloc.0", "br",
       "call", "castclass", "ldfld", "call", "stloc.0", "br",
       "ldloc.0", "callvirt", "ldarg.1", "call", "callvirt",
       "ldloc.0", "ldarg.2", "callvirt", "ldloc.0", "ldarg.0", "callvirt", "ldloc.0", "ret")
BRANCHES, MERGE = (0x211C8B, 0x211CA5, 0x211CBF), 0x211CD9
OPERANDS = {
    3: 0x06001269, 4: 0x04001BF8, 5: 0x04001C8C, 6: 0x2B000282,
    9: 0x06001269, 10: 0x04001BF8, 11: 0x04001C8D, 12: 0x2B000283,
    15: 0x06001269, 16: 0x02000251, 17: 0x04000D03, 18: 0x2B000284,
    22: 0x06000956, 24: 0x0A0001F6, 25: 0x0A00017C,
    28: 0x06003B17, 31: DECLARATION,
}
PLAYER_ID = 0x02000AC8


def check_factory_flow(record, proof):
    """Check the fixed factory paths; every receiver must originate at one typed clone."""
    need(record.get("assembly")==GAME and record.get("declaring_type_token")=="0x020009d2"
         and record.get("metadata_token")=="0x06003b0f" and record.get("type")=="AbstractPlayerController"
         and record.get("name")=="Create" and record.get("signature_hex")==FACTORY_SIGNATURE
         and record.get("local_signature_hex")==FACTORY_LOCALS,
         "level_init_caller_changed")
    ops=record.get("instructions") or []
    need(tuple(i.get("opcode") for i in ops)==OPS, "level_init_factory_shape_changed")
    need([str(o) for o in BRANCHES]==ops[1].get("operand")
         and tuple(ops[i]["offset"] for i in (3,9,15))==BRANCHES
         and ops[2].get("operand")==BRANCHES[0] and ops[21]["offset"]==MERGE
         and all(ops[i].get("operand")==MERGE for i in (8,14,20))
         and ops[31].get("offset")==OFFSET,"level_init_factory_flow_changed")
    need(proof=={ops[i]["offset"]:(ROUTES[k][2]&0xffffff,k) for i,k in zip((6,12,18),ROUTES)},
         "level_init_unverified_clone_receivers")
    slot=ops[31].get("operand")
    need(isinstance(slot,dict) and (slot.get("table"),slot.get("rid"),slot.get("symbol"))==
         ("MethodDef", DECLARATION&0xffffff, "AbstractPlayerController::LevelInit"),
         "level_init_slot_operand_changed")
    return ops


def prove_slot_rows(tables):
    types,methods=rows(tables,"TypeDef"),rows(tables,"MethodDef")
    base=get(types,CONTROLLER)
    enum=get(types,PLAYER_ID)
    enum_base=enum.Extends
    storage=[edge.row for edge in enum.FieldList if not edge.row.Flags.fdStatic]
    need(type_name(enum)=="PlayerId" and table_name(enum_base)=="TypeRef"
         and type_name(enum_base.row)=="System.Enum" and len(storage)==1
         and str(storage[0].Name)=="value__" and blob(storage[0].Signature)==b"\x06\x08"
         and storage[0].Flags.fdRTSpecialName and storage[0].Flags.fdSpecialName,
         "level_init_wrong_playerid_abi")
    selected={}
    scope = {id(base)}
    for token,(typename,method,_) in ((CONTROLLER,("AbstractPlayerController",DECLARATION,None)),*ROUTES.items()):
        owner=get(types,token)
        m=checked_method(tables,token,method,typename,"LevelInit",SIGNATURE,False)
        candidates=[e.row for e in owner.MethodList
                    if str(e.row.Name)=="LevelInit" and blob(e.row.Signature).hex()==SIGNATURE]
        need(len(candidates)==1 and candidates[0] is m, "level_init_ambiguous_virtual_slot")
        root=token==CONTROLLER
        flags=m.Flags
        need(flags.mdVirtual and flags.mdFamily and not flags.mdFinal and not flags.mdAbstract
             and bool(flags.mdNewSlot)==root and bool(flags.mdReuseSlot)!=root
             and int(m.Rva)>0 and m.ImplFlags.miIL and m.ImplFlags.miManaged and not m.ImplFlags.miInternalCall,
             "level_init_wrong_virtual_slot_flags")
        if not root:
            need(not owner.Flags.tdAbstract and table_name(owner.Extends)=="TypeDef"
                 and owner.Extends.row is base,"level_init_wrong_clone_hierarchy")
            selected[token]=method
            scope.add(id(owner))
    known={id(get(methods,m)) for m in set(selected.values())|{DECLARATION}}
    for impl in rows(tables,"MethodImpl"):
        owner=getattr(getattr(impl,"Class",None),"row",None)
        if id(owner) not in scope:
            continue
        for link in (impl.MethodDeclaration,impl.MethodBody):
            method=getattr(link,"row",None)
            need(method is not None and table_name(link) in ("MethodDef","MemberRef"),
                 "level_init_unresolved_explicit_slot")
            need(id(method) not in known and not (str(method.Name)=="LevelInit" and
                 blob(method.Signature).hex()==SIGNATURE), "level_init_explicit_slot_redirect")
    return selected


def prove_original_factory_levelinit(original_path, factory_record, clone_proof):
    """Return only exact TypeDef→MethodDef entries; no fallback base method."""
    check_factory_flow(factory_record,clone_proof)
    md=Metadata(Path(original_path))
    try:
        tables=md.game.net.mdtables
        assembly=rows(tables,"Assembly")
        need(len(assembly)==1 and str(assembly[0].Name)=="Assembly-CSharp",
             "level_init_wrong_assembly")
        factory=checked_method(tables,CONTROLLER,FACTORY,"AbstractPlayerController","Create",
                               FACTORY_SIGNATURE,True)
        _,raw=checked_body(md.game,factory,factory_record,FACTORY_SIGNATURE,"Create",GAME,
                           FACTORY_LOCALS,OPERANDS,keep_raw=True)
        need(isinstance(raw[1].operand,list) and tuple(raw[1].operand)==BRANCHES,
             "level_init_wrong_raw_switch")
        prove_local_enum_i4(md,rows(tables,"TypeDef"),0x2b20)
        return {"offset":OFFSET,"declaration":DECLARATION,"targets":prove_slot_rows(tables)}
    finally:
        md.close()
