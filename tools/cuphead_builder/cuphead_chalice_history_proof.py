"""Authenticate the original PlayerManager Boolean[] that survives level changes."""
from hashlib import sha256

from tools.cuphead_builder.cuphead_collision_layout import blob, identity, rows, table_name, type_name
from tools.cuphead_builder.cuphead_player_mugman_flag_proof import all_direct_uses
from tools.cuphead_builder.cuphead_stats_level_events_proof import verify_event_caller
from tools.cuphead_builder.cuphead_transform_list_proof import GAME, at, exact_body, same_assembly

FIELD=0x040048cb
CCTOR,RESET,UNEQUIP,STATS=0x06004280,0x06001290,0x0600425b,0x060042c8
NEW,STORE=0x23c11a,0x23c11f
ALL_USES={
    0x06000e36:(0x8f21e,0x8f22a,0x8f236,0x8f268),
    RESET:(0x4af19,0x4af21),
    0x060012f1:(0x4cd44,0x4cd5b),
    0x06003861:(0x201acd,0x201af7),
    UNEQUIP:(0x23ad47,),
    STATS:(0x23c902,0x23c90e,0x23c91b),
    0x06005761:(0x68431,0x68448),
    0x060082fd:(0x1faaff,),
    0x06008351:(0x200acf,0x200ae5,0x200b63,0x200b8b,0x200bd3,0x200bfb),
}
ARRAY_ACCESS={
    RESET:((0x4af20,"stelem.i1"),(0x4af28,"stelem.i1")),
    UNEQUIP:((0x23ad4e,"stelem.i1"),),
    STATS:((0x23c8e7,"ldelem.u1"),(0x23c908,"ldelem.u1"),(0x23c914,"ldelem.u1"),(0x23c92b,"ldelem.u1")),
}
CALLERS={
    CCTOR:("PlayerManager","0x02000acb",".cctor","000001",True,
           "ff420e9e77e2f01e53b07c47062744ba85c25d82bae72170dacf085283f05741"),
    UNEQUIP:("PlayerManager","0x02000acb","OnChaliceCharmUnequipped","00010111ab20",True,
             "1f278dc752b6e3d300b0c19e00e2bd7db6e271f5dd6ddb4e8cf3c2f80f5ccfa4"),
    RESET:("Level","0x02000491","ResetPreviousLevelInfo","000001",True,
           "f4f694d88243a0d1b43a655fd1081eb0d896984f2eb2c22061e39ba887cc9c3b"),
}


class ChaliceHistoryError(ValueError):
    pass


def need(value,label):
    if not value:
        raise ChaliceHistoryError(label)


def verify_scoped_caller(token,record):
    if token==STATS:
        verify_event_caller(token,record)
        exact="stats_chalice_access_changed"
    else:
        *who,body=CALLERS[token]
        need(tuple(record.get(k) for k in ("assembly","type","declaring_type_token","name",
                                          "signature_hex","is_static","exception_handlers"))==
             (GAME,*who,[]) and sha256(bytes.fromhex("".join(x["bytes"] for x in record["instructions"]))).hexdigest()==body,
             "stats_chalice_caller_changed")
        exact="stats_chalice_access_changed"
    numbered={x["offset"]:x for x in record["instructions"]}
    field_spans=((STORE,"stsfld"),) if token==CCTOR else tuple((i,"ldsfld") for i in ALL_USES[token])
    for off,op in field_spans:
        x=numbered.get(off,{})
        y=x.get("operand") or {}
        need(x.get("opcode")==op and tuple(y.get(k) for k in ("kind","table","rid","declaring_type_token","symbol"))==
             ("metadata_token","Field",0x48cb,"0x02000acb","PlayerManager::playerWasChalice"),exact)
    if token==CCTOR:
        x=numbered[NEW]
        y=x["operand"]
        need(x["opcode"]=="newarr" and numbered[NEW-1]["opcode"]=="ldc.i4.2" and
             (y.get("table"),y.get("rid"),y.get("symbol"))==("TypeRef",0xa2,"System.Boolean"),exact)
    for off,op in ARRAY_ACCESS.get(token,()):
        need(numbered.get(off,{}).get("opcode")==op,exact)
    return True


def receipt():
    return dict(field=FIELD,cctor=CCTOR,new=NEW,store=STORE,element=0x010000a2,length=2,
                methods=(RESET,UNEQUIP,STATS),covers_class_initialization=False)


def prove_chalice_history(md,game):
    pe=md.game
    t=pe.net.mdtables
    owner=at(t,"TypeDef",0xacb)
    field=at(t,"Field",0x48cb)
    flags=field.Flags
    need(type_name(owner)=="PlayerManager" and sum(e.row is field for e in owner.FieldList)==1
         and str(field.Name)=="playerWasChalice" and blob(field.Signature).hex()=="061d02"
         and flags.fdStatic and not (flags.fdHasFieldRVA or flags.fdHasDefault or flags.fdLiteral)
         and not any(str(x.Name)=="playerWasChalice" for x in rows(t,"MemberRef")),
         "stats_chalice_static_bool_array_unverified")
    boolean=at(t,"TypeRef",0xa2)
    clr=md.load(md.directory/"mscorlib.dll").net.mdtables
    assembly=at(clr,"Assembly",1)
    need(type_name(boolean)=="System.Boolean" and identity(assembly)[-1]==bytes.fromhex("b77a5c561934e089")
         and same_assembly(boolean.ResolutionScope,assembly,"mscorlib"),"stats_chalice_bool_scope_unverified")
    expected={k:tuple((off,"ldsfld") for off in offsets) for k,offsets in ALL_USES.items()}
    expected[CCTOR]=((STORE,"stsfld"),)
    need(all_direct_uses(pe,t,FIELD)==expected,"stats_chalice_direct_use_set_changed")
    for token in (CCTOR,RESET,UNEQUIP,STATS):
        row=game[token]
        verify_scoped_caller(token,row)
        offsets={x["offset"]:i for i,x in enumerate(row["instructions"])}
        edges={offsets[off]:FIELD for off,_ in expected[token]}
        if token==CCTOR:
            edges[offsets[NEW]]=0x010000a2
        exact_body(pe,game,int(row["declaring_type_token"],16)&0xffffff,token&0xffffff,row["name"],
                   row["signature_hex"],edges=edges)
    return receipt()
