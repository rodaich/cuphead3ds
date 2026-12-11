"""Exact original Cuphead singleton and bootstrap flags with empty class init."""
from hashlib import sha256

from tools.cuphead_builder.cuphead_collision_layout import rows,type_name
from tools.cuphead_builder.cuphead_player_mugman_flag_proof import all_direct_uses,verify_flag_field
from tools.cuphead_builder.cuphead_transform_list_proof import GAME,at,exact_body

OWNER=0x020003ed
CURRENT,LIGHT,FULL=0x0400170a,0x04001708,0x04001709
GET,SET,INIT,UPDATE,CCTOR=0x06000d90,0x06000d91,0x06000d92,0x06000d98,0x06000d99
SOURCES={
    GET:("get_Current","0000128fb4",True,"26fa3eb4fe23e93f86c6af55855ded49fee84498c745d160075219ef3b190a9a"),
    SET:("set_Current","000101128fb4",True,"913f8bbf22d38ebaf189ab12f05cf15ecf5ffbf6c7ae28df8be07cba13c52890"),
    INIT:("Init","00010102",True,"6cee413cd4047fd443967f23b436b8990638cd20fa63b4a370472b56bfbc38cb"),
    UPDATE:("Update","200001",False,"20426b2a0731cfc9f3a99b3c785b70c413db8957f57c566a091556f242f9705c"),
    CCTOR:(".cctor","000001",True,"684888c0ebb17f374298b65ee2807526c066094c701bcc7ebbe1c1095f494fc1"),
}
FIELDS={CURRENT:("<Current>k__BackingField","06128fb4"),LIGHT:("didLightInit","0602"),FULL:("didFullInit","0602")}
SITES={
    GET:{0x8c84c:(CURRENT,"ldsfld")},SET:{0x8c854:(CURRENT,"stsfld")},
    INIT:{0x8c88d:(LIGHT,"ldsfld"),0x8c898:(LIGHT,"stsfld"),0x8c8aa:(LIGHT,"stsfld"),
          0x8c91c:(FULL,"stsfld")},
    UPDATE:{0x8ca22:(FULL,"ldsfld")},
}
WRITES={0x8c898:0,0x8c8aa:1,0x8c91c:1}


def need(ok,label):
    if not ok:
        raise ValueError(label)


def receipt():
    return {"owner":OWNER,"current":CURRENT,"light":LIGHT,"full":FULL,"cctor":CCTOR}


def scoped_sites(token,method):
    name,sig,static,digest=SOURCES[token]
    code=method["instructions"]
    need(tuple(method.get(k) for k in ("assembly","declaring_type_token","name","signature_hex",
                                       "is_static","exception_handlers"))==
         (GAME,"0x020003ed",name,sig,static,[]) and
         sha256(bytes.fromhex("".join(i["bytes"] for i in code))).hexdigest()==digest,
         "boot_statics_body_changed")
    sites=SITES.get(token,{})
    by_offset={i["offset"]:(n,i) for n,i in enumerate(code)}
    for addr,(field,op) in sites.items():
        n,ins=by_offset[addr]
        o=ins.get("operand") or {}
        need(ins["opcode"]==op and tuple(o.get(k) for k in ("kind","table","rid","declaring_type_token","symbol"))==
             ("metadata_token","Field",field&0xffffff,"0x020003ed","Cuphead::"+FIELDS[field][0]),
             "boot_statics_field_changed")
        if addr in WRITES:
            need(n>0 and code[n-1]["opcode"]==f"ldc.i4.{WRITES[addr]}","boot_statics_init_literal_changed")
    return sites


def prove_boot_statics(md,methods):
    t=md.game.net.mdtables
    cls=at(t,"TypeDef",OWNER&0xffffff)
    need(str(at(t,"Assembly",1).Name)=="Assembly-CSharp" and type_name(cls)=="Cuphead",
         "boot_statics_wrong_scope")
    for field,(name,sig) in FIELDS.items():
        verify_flag_field(t,OWNER,field,name,sig,True,False)
        expected={}
        for token,access in SITES.items():
            hits=tuple((site,op) for site,(f,op) in access.items() if f==field)
            if hits:
                expected[token]=hits
        need(not any(str(m.Name)==name for m in rows(t,"MemberRef")) and
             all_direct_uses(md.game,t,field)==expected,"boot_statics_raw_use_set_changed")
    for token,method in SOURCES.items():
        name,sig,static,_=method
        uses=scoped_sites(token,methods[token])
        code=methods[token]["instructions"]
        raw,_=exact_body(md.game,methods,OWNER&0xffffff,token&0xffffff,name,sig,
                         edges={n:uses[i["offset"]][0] for n,i in enumerate(code) if i["offset"] in uses})
        row=at(t,"MethodDef",token&0xffffff)
        need(bool(row.Flags.mdStatic)==static,"boot_statics_wrong_method_flags")
        if token==CCTOR:
            need([i.opcode.name for i in raw]==["ret"] and row.Flags.mdSpecialName and row.Flags.mdRTSpecialName
                 and sum(str(m.row.Name)==".cctor" for m in cls.MethodList)==1,
                 "boot_statics_unexpected_class_initialization")
    return receipt()
