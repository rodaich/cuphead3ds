"""Verify the original Triggers class initialization and both signed Int32 slots."""
from hashlib import sha256

from tools.cuphead_builder.cuphead_collision_layout import rows, type_name
from tools.cuphead_builder.cuphead_player_mugman_flag_proof import all_direct_uses, verify_flag_field
from tools.cuphead_builder.cuphead_transform_list_proof import GAME, at, exact_body

OWNER,CCTOR=0x020009bb,0x06003a6d
BOSSES,HEALTH=0x04004296,0x04004297
STATS_INIT,SET_HEALTH=0x060042c8,0x060042e6
NAMES={BOSSES:"DefeatXBossesAsChaliceTrigger",HEALTH:"HP9Trigger"}
WRITES={0x210434:BOSSES,0x21043b:HEALTH}
DIGESTS={
    CCTOR:"7b35b28546da56c61744417af7ae580b00bf68d3b5b3a1fe884c506359eb89e4",
    STATS_INIT:"386134af5093b0ed816bcbe4703e32c57706b6e63581f500c857ee8b0ffd4a76",
    SET_HEALTH:"765267a7af9703d204fafe5dc75927cc13d73d236e922d4c026ed9a5fdf29f30",
}


def need(ok,label):
    if not ok:
        raise ValueError(label)


def field_at(row,field,opcode):
    op=row.get("operand") or {}
    need(row.get("opcode")==opcode and
         tuple(op.get(k) for k in ("kind","table","rid","declaring_type_token","symbol"))==
         ("metadata_token","Field",field&0xffffff,"0x020009bb","Triggers::"+NAMES[field]),
         "triggers_field_identity_mismatch")


def read_sites(methods):
    uses={k:{} for k in NAMES}
    for method,row in methods.items():
        for ins in row.get("instructions") or ():
            op=ins.get("operand")
            if not isinstance(op,dict) or op.get("table")!="Field" or not isinstance(op.get("rid"),int):
                continue
            field=0x04000000|op["rid"]
            if field in uses:
                field_at(ins,field,ins["opcode"])
                uses[field].setdefault(method,[]).append((ins["offset"],ins["opcode"]))
    return {f:{m:tuple(s) for m,s in by_m.items()} for f,by_m in uses.items()}


def verify_scoped_method(token,row):
    expected={CCTOR:("0x020009bb",".cctor","000001",True),
              STATS_INIT:("0x02000ad3","LevelInit","200001",False),
              SET_HEALTH:("0x02000ad3","SetHealth","20010108",False)}
    ins=row["instructions"]
    need(tuple(row.get(k) for k in ("assembly","declaring_type_token","name","signature_hex",
                                    "is_static","exception_handlers"))==(GAME,*expected[token],[])
         and sha256(bytes.fromhex("".join(i["bytes"] for i in ins))).hexdigest()==DIGESTS[token],
         "triggers_original_method_changed")
    offsets={i["offset"]:i for i in ins}
    if token==CCTOR:
        need([(i["offset"],i["opcode"]) for i in ins]==
             [(0x210432,"ldc.i4.s"),(0x210434,"stsfld"),(0x210439,"ldc.i4.s"),(0x21043b,"stsfld"),
              (0x210440,"ret")] and
             (ins[0]["operand"],ins[2]["operand"])==(10,9),"triggers_initializer_changed")
        for off,field in WRITES.items():
            field_at(offsets[off],field,"stsfld")
        return {}
    site={STATS_INIT:0x23ca23,SET_HEALTH:0x23d727}[token]
    field_at(offsets[site],HEALTH,"ldsfld")
    return {site:HEALTH}


def verify_archive(methods):
    reads=read_sites(methods)
    for field in NAMES:
        stores=tuple((m,s) for m,uses in reads[field].items() for s,op in uses if op=="stsfld")
        need(stores==((CCTOR,next(s for s,f in WRITES.items() if f==field)),) and
             all(op in ("stsfld","ldsfld") for uses in reads[field].values() for _,op in uses),
             "triggers_unverified_write_or_address")
    need(reads[HEALTH]=={CCTOR:((0x21043b,"stsfld"),),
                        STATS_INIT:((0x23ca23,"ldsfld"),),SET_HEALTH:((0x23d727,"ldsfld"),)},
         "triggers_health_reads_changed")
    for token in DIGESTS:
        verify_scoped_method(token,methods[token])
    return reads


def receipt(before_field_init):
    return {"owner":OWNER,"cctor":CCTOR,"fields":(BOSSES,HEALTH),"before_field_init":before_field_init}


def prove_triggers_statics(md,methods):
    uses=verify_archive(methods)
    pe=md.game
    t=pe.net.mdtables
    need(str(at(t,"Assembly",1).Name)=="Assembly-CSharp","triggers_wrong_image")
    for field,name in NAMES.items():
        cls,_=verify_flag_field(t,OWNER,field,name,"0608",True,True)
        need(type_name(cls)=="Triggers" and not any(str(m.Name)==name for m in rows(t,"MemberRef")) and
             all_direct_uses(pe,t,field)==uses[field],"triggers_raw_field_identity_changed")
    for token in DIGESTS:
        row=methods[token]
        targets={off:f for f,locations in uses.items() for off,_ in locations.get(token,())}
        edges={n:targets[x["offset"]] for n,x in enumerate(row["instructions"]) if x["offset"] in targets}
        exact_body(pe,methods,int(row["declaring_type_token"],16)&0xffffff,token&0xffffff,
                   row["name"],row["signature_hex"],edges=edges)
    cctor=at(t,"MethodDef",CCTOR&0xffffff)
    cls=at(t,"TypeDef",OWNER&0xffffff)
    need(cctor.Flags.mdRTSpecialName and cctor.Flags.mdSpecialName and cctor.Flags.mdStatic and
         sum(str(x.row.Name)==".cctor" for x in cls.MethodList)==1,"triggers_wrong_cctor_flags")
    return receipt(bool(cls.Flags.tdBeforeFieldInit))
