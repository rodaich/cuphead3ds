"""Authenticate the two Dice Palace static reads reached from original LevelInit."""
from hashlib import sha256

from tools.cuphead_builder.cuphead_collision_layout import rows, type_name
from tools.cuphead_builder.cuphead_player_mugman_flag_proof import all_direct_uses, verify_flag_field
from tools.cuphead_builder.cuphead_stats_level_events_proof import verify_event_caller
from tools.cuphead_builder.cuphead_transform_list_proof import GAME, at, exact_body

OWNER=0x020005d4
FIRST,PLAYER=0x04002642,0x04002643
CCTOR,STATS=0x06001d5f,0x060042c8
SLOTS={
    FIRST:("IS_FIRST_ENTRY","0602",{
        0x060012c6:((0x4b9ef,"ldsfld"),(0x4bb52,"ldsfld")),
        0x06001d5a:((0x10b45c,"stsfld"),),
        0x06001d5b:((0x10b4b8,"stsfld"),),
        0x06001d5c:((0x10b4fe,"stsfld"),),
        CCTOR:((0x10b638,"stsfld"),),
        0x06003ce7:((0x219518,"ldsfld"),(0x2195f1,"ldsfld")),
        STATS:((0x23c93b,"ldsfld"),),
        0x06006863:((0x10baa1,"stsfld"),),
    }),
    PLAYER:("CHALICE_PLAYER","0608",{
        0x060003b0:((0x5ec32,"stsfld"),(0x5ec63,"stsfld")),
        0x06001d5b:((0x10b4b2,"stsfld"),),
        0x06001d5c:((0x10b4f8,"stsfld"),),
        CCTOR:((0x10b63e,"stsfld"),),
        STATS:((0x23c951,"ldsfld"),),
    }),
}
WRITES={
    CCTOR:{0x10b638:1,0x10b63e:-1},
    0x060003b0:{0x5ec32:0,0x5ec63:1},
    0x06001d5a:{0x10b45c:1},
    0x06001d5b:{0x10b4b2:-1,0x10b4b8:1},
    0x06001d5c:{0x10b4f8:-1,0x10b4fe:1},
    0x06006863:{0x10baa1:0},
}
CCTOR_DIGEST="ade0cc503fabde454ae5876798cbd8236a3cc330bdd0e42ec18b0758d5fa9d9d"


def need(condition,label):
    if not condition:
        raise ValueError(label)


def receipt():
    return {"first_entry":FIRST,"chalice_player":PLAYER,"cctor":CCTOR,"covers_runtime_initialization":False}


def level_init_reads(record):
    verify_event_caller(STATS,record)
    by_offset={i["offset"]:i for i in record["instructions"]}
    sites={}
    for field,(name,_,uses) in SLOTS.items():
        ((offset,opcode),)=uses[STATS]
        i=by_offset[offset]
        op=i.get("operand") or {}
        need(i["opcode"]==opcode and
             tuple(op.get(k) for k in ("kind","table","rid","declaring_type_token","symbol"))==
             ("metadata_token","Field",field&0xffffff,"0x020005d4","DicePalaceMainLevelGameInfo::"+name),
             "dice_palace_level_init_read_changed")
        sites[offset]=field
    return sites


def verify_archive(methods):
    for field,(name,_,expected) in SLOTS.items():
        seen={}
        for token,method in methods.items():
            uses=[]
            for i in method.get("instructions") or ():
                op=i.get("operand")
                if not isinstance(op,dict) or op.get("table")!="Field" or op.get("rid")!=field&0xffffff:
                    continue
                need((op.get("kind"),op.get("declaring_type_token"),op.get("symbol"))==
                     ("metadata_token","0x020005d4","DicePalaceMainLevelGameInfo::"+name),
                     "dice_palace_field_scope_changed")
                uses.append((i["offset"],i["opcode"]))
            if uses:
                seen[token]=tuple(uses)
        need(seen==expected,"dice_palace_direct_uses_changed")
    cctor=methods[CCTOR]
    code=cctor["instructions"]
    need(tuple(cctor.get(k) for k in ("assembly","declaring_type_token","name","signature_hex","is_static",
                                     "exception_handlers"))==(GAME,"0x020005d4",".cctor","000001",True,[])
         and sha256(bytes.fromhex("".join(i["bytes"] for i in code))).hexdigest()==CCTOR_DIGEST
         and [(i["offset"],i["opcode"]) for i in code[-5:]]==
         [(0x10b637,"ldc.i4.1"),(0x10b638,"stsfld"),(0x10b63d,"ldc.i4.m1"),
          (0x10b63e,"stsfld"),(0x10b643,"ret")],"dice_palace_cctor_changed")
    level_init_reads(methods[STATS])
    for method,writes in WRITES.items():
        code=methods[method]["instructions"]
        by_offset={i["offset"]:n for n,i in enumerate(code)}
        for site,value in writes.items():
            n=by_offset[site]
            need(n>0 and code[n-1]["opcode"]=="ldc.i4."+("m1" if value==-1 else str(value)),
                 "dice_palace_original_write_changed")


def prove_dice_palace_statics(md,methods):
    verify_archive(methods)
    pe=md.game
    t=pe.net.mdtables
    need(str(at(t,"Assembly",1).Name)=="Assembly-CSharp","dice_palace_wrong_image")
    for field,(name,sig,expected) in SLOTS.items():
        owner,_=verify_flag_field(t,OWNER,field,name,sig,True,True)
        need(type_name(owner)=="DicePalaceMainLevelGameInfo" and
             not any(str(m.Name)==name for m in rows(t,"MemberRef")) and
             all_direct_uses(pe,t,field)==expected,"dice_palace_raw_field_identity_changed")
    for token in {m for _,_,uses in SLOTS.values() for m in uses}:
        m=methods[token]
        targets={off:field for field,(_,_,uses) in SLOTS.items() for off,_ in uses.get(token,())}
        edges={n:targets[x["offset"]] for n,x in enumerate(m["instructions"]) if x["offset"] in targets}
        exact_body(pe,methods,int(m["declaring_type_token"],16)&0xffffff,token&0xffffff,
                   m["name"],m["signature_hex"],edges=edges)
    m=at(t,"MethodDef",CCTOR&0xffffff)
    cls=at(t,"TypeDef",OWNER&0xffffff)
    need(m.Flags.mdRTSpecialName and m.Flags.mdSpecialName and m.Flags.mdStatic and
         sum(str(x.row.Name)==".cctor" for x in cls.MethodList)==1,"dice_palace_wrong_cctor_flags")
    return receipt()
