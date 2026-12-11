"""Prove the original DLC achievement string class without publishing its literals."""
from hashlib import sha256

from tools.cuphead_builder.cuphead_collision_layout import (
    blob, rows, type_name, CilMethodBody, _DnfileMethodBodyReader,
)
from tools.cuphead_builder.cuphead_player_manager_store_proof import body_code_bytes
from tools.cuphead_builder.cuphead_player_mugman_flag_proof import raw_token
from tools.cuphead_builder.cuphead_transform_list_proof import GAME, at, exact_body
from tools.cuphead_builder.cuphead_triggers_static_proof import STATS_INIT, SET_HEALTH, verify_scoped_method

OWNER,CCTOR=0x020009ba,0x06003a6c
FIRST,COUNT=0x04004288,14
NAMES=("CompleteWorldDLC","ARankWorldDLC","DefeatBossAsChalice","DefeatXBossesAsChalice",
       "ChaliceSuperWin","DefeatAllKOG","DefeatKOGGauntlet","DefeatSaltbaker","SRankAnyDLC","HP9",
       "DefeatDevilPhase2","Paladin","DefeatBossDLCWeapon","DefeatBossNoMinions")
HP9=FIRST+9
READERS={STATS_INIT:0x23ca42,SET_HEALTH:0x23d746}
DIGEST="7e29dd96e2521b8d4a2592b66d35035620f93309eebfd6691736ea13e349b04b"


def need(ok,label):
    if not ok:
        raise ValueError(label)


def check_operand(row,field,op):
    operand=row.get("operand") or {}
    need(row["opcode"]==op and tuple(operand.get(k) for k in
        ("kind","table","rid","declaring_type_token","symbol"))==
        ("metadata_token","Field",field&0xffffff,"0x020009ba","DLC::"+NAMES[field-FIRST]),
        "dlc_field_identity_changed")


def receipt(late):
    return {"owner":OWNER,"cctor":CCTOR,"first":FIRST,"count":COUNT,"before_field_init":late}


def verify_cctor(row):
    code=row["instructions"]
    need(tuple(row.get(f) for f in ("assembly","declaring_type_token","name","signature_hex","is_static",
                                    "exception_handlers"))==(GAME,"0x020009ba",".cctor","000001",True,[])
         and sha256(bytes.fromhex("".join(i["bytes"] for i in code))).hexdigest()==DIGEST
         and len(code)==2*COUNT+1 and (code[-1]["offset"],code[-1]["opcode"])==(0x210430,"ret"),
         "dlc_cctor_changed")
    slots={}
    for n in range(COUNT):
        literal,store=code[2*n:2*n+2]
        literal_source=literal.get("operand") or {}
        need((literal["offset"],literal["opcode"],store["offset"])==(0x2103a4+10*n,"ldstr",0x2103a9+10*n)
             and literal_source.get("kind")=="string" and isinstance(literal_source.get("value"),str),
             "dlc_literal_missing")
        check_operand(store,FIRST+n,"stsfld")
        slots[store["offset"]]=FIRST+n
    return slots


def verify_read(token,row):
    verify_scoped_method(token,row)
    site=READERS[token]
    hit=[i for i in row["instructions"] if i["offset"]==site]
    need(len(hit)==1,"dlc_hp9_loader_changed")
    check_operand(hit[0],HP9,"ldsfld")
    return {site:HP9}


def audited_sites(game):
    result={FIRST+n:{} for n in range(COUNT)}
    for token,row in game.items():
        for i in row.get("instructions") or ():
            operand=i.get("operand")
            if not isinstance(operand,dict) or operand.get("table")!="Field":
                continue
            rid=operand.get("rid")
            if type(rid) is not int or 0x04000000|rid not in result:
                continue
            field=0x04000000|rid
            check_operand(i,field,i["opcode"])
            result[field].setdefault(token,[]).append((i["offset"],i["opcode"]))
    return {f:{k:tuple(v) for k,v in x.items()} for f,x in result.items()}


def raw_sites(pe,tables):
    fields={FIRST+n:{} for n in range(COUNT)}
    wanted=tuple(field.to_bytes(4,"little") for field in fields)
    for rid,m in enumerate(rows(tables,"MethodDef"),1):
        if not m.Rva or not m.ImplFlags.miIL or m.Flags.mdPinvokeImpl:
            continue
        code=body_code_bytes(pe,int(m.Rva))
        if not any(token in code for token in wanted):
            continue
        for ins in CilMethodBody(_DnfileMethodBodyReader(pe,m)).instructions:
            token=raw_token(ins)
            if token in fields:
                fields[token].setdefault(0x06000000|rid,[]).append((ins.offset,ins.opcode.name))
    return {field:{method:tuple(sites) for method,sites in uses.items()} for field,uses in fields.items()}


def prove_dlc_statics(md,game):
    cctor=game[CCTOR]
    scopes=verify_cctor(cctor)
    audit=audited_sites(game)
    pe=md.game
    t=pe.net.mdtables
    owner=at(t,"TypeDef",OWNER&0xffffff)
    need(raw_sites(pe,t)==audit,"dlc_direct_uses_disagree")
    need(str(at(t,"Assembly",1).Name)=="Assembly-CSharp" and type_name(owner)=="DLC",
         "dlc_wrong_original_image")
    for i,name in enumerate(NAMES):
        field=FIRST+i
        raw=at(t,"Field",field&0xffffff)
        flags=raw.Flags
        expected=audit[field]
        stores=[(m,site) for m,sites in expected.items() for site,op in sites if op=="stsfld"]
        need(str(raw.Name)==name and blob(raw.Signature).hex()=="060e" and
             sum(e.row is raw for e in owner.FieldList)==1 and flags.fdStatic and flags.fdPublic and
             flags.fdInitOnly and not (flags.fdLiteral or flags.fdHasDefault or flags.fdHasFieldRVA) and
             not any(str(m.Name)==name and blob(m.Signature).hex()=="060e" for m in rows(t,"MemberRef")) and
             stores==[(CCTOR,0x2103a9+10*i)] and
             all(op in ("ldsfld","stsfld") for sites in expected.values() for _,op in sites),
             "dlc_original_readonly_field_unverified")
    c=at(t,"MethodDef",CCTOR&0xffffff)
    need(c.Flags.mdStatic and c.Flags.mdRTSpecialName and c.Flags.mdSpecialName and
         sum(str(e.row.Name)==".cctor" for e in owner.MethodList)==1,"dlc_cctor_flags_unverified")
    code,_=exact_body(pe,game,OWNER&0xffffff,CCTOR&0xffffff,".cctor","000001",
                       edges={i:scopes[row["offset"]] for i,row in enumerate(cctor["instructions"])
                              if row["offset"] in scopes})
    for n in range(COUNT):
        ins=code[n*2]
        token=getattr(ins.operand,"value",0)
        record=cctor["instructions"][n*2]
        source=pe.net.user_strings.get(token&0xffffff)
        need(token>>24==0x70 and isinstance(getattr(source,"value",None),str) and
             source.value==record["operand"]["value"],"dlc_unverified_literal")
    for token in READERS:
        site,=verify_read(token,game[token])
        row=game[token]
        offsets={i["offset"]:n for n,i in enumerate(row["instructions"])}
        exact_body(pe,game,0xad3,token&0xffffff,row["name"],row["signature_hex"],edges={offsets[site]:HP9})
    return receipt(bool(owner.Flags.tdBeforeFieldInit))
