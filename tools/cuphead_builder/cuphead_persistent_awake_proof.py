"""Authenticate the two original Awake call sites moving their owner to DontDestroyOnLoad."""
from hashlib import sha256

from tools.cuphead_builder.cuphead_collision_layout import blob,table_name,type_name
from tools.cuphead_builder.cuphead_transform_list_proof import GAME,at,exact_body

GET_OWNER,DONT_DESTROY=0x0a00015c,0x0a000430
SITES={
    0x06000d96:(0x020003ed,"Cuphead",
                "36b8ac8b58b0197a0fc3302a5b7609eee742a115c1b8ee9e4e548bf1b24b9abb",
                (0x8c96a,0x8c976,0x8c97c,0x8c99b),0x8c9a0),
    0x0600443c:(0x02000afc,"SceneLoader",
                "e420ef31ff0cef8a7fcdb7f239c9147ced04d50f0abcddcfe7d5bccc536767d9",
                (0x23f979,),0x23f97e),
}
MEMBERS=((GET_OWNER,"UnityEngine.Component","get_gameObject","20001249",False),
         (DONT_DESTROY,"UnityEngine.Object","DontDestroyOnLoad","000101128205",True))


def need(ok,label):
    if not ok:
        raise ValueError(label)


def receipt():
    return {token:(owner,go,keep) for token,(owner,_,_,go,keep) in SITES.items()}


def verify_caller(token,record):
    owner,name,digest,gets,keep=SITES[token]
    code=record["instructions"]
    need(tuple(record.get(k) for k in ("assembly","declaring_type_token","type","name","signature_hex",
                                       "is_static","exception_handlers"))==
         (GAME,f"0x{owner:08x}",name,"Awake","200001",False,[]) and
         sha256(bytes.fromhex("".join(i["bytes"] for i in code))).hexdigest()==digest,
         "unverified_persistent_awake_caller")
    sites={off:GET_OWNER for off in gets}
    sites[keep]=DONT_DESTROY
    lookup={i["offset"]:i for i in code}
    for token,cla,name,sig,_ in MEMBERS:
        for off in (k for k,v in sites.items() if v==token):
            i=lookup[off]
            op=i.get("operand") or {}
            need(i["opcode"]=="call" and tuple(op.get(k) for k in
                 ("kind","table","rid","symbol","signature_hex","scope_assembly","scope_public_key_token"))==
                 ("metadata_token","MemberRef",token&0xffffff,cla+"::"+name,sig,"UnityEngine.CoreModule",""),
                 "unverified_persistent_awake_engine_call")
    return sites


def prove_persistent_awake(md,methods):
    t=md.game.net.mdtables
    for token,cla,name,sig,is_static in MEMBERS:
        m=at(t,"MemberRef",token&0xffffff)
        need(str(m.Name)==name and blob(m.Signature).hex()==sig and
             table_name(m.Class)=="TypeRef" and type_name(m.Class.row)==cla,"persistent_awake_wrong_member")
        _,owner,module=md.resolve_ref(t,m.Class.row)
        need(module=="UnityEngine.CoreModule" and
             sum(str(x.row.Name)==name and blob(x.row.Signature).hex()==sig and
                 bool(x.row.Flags.mdStatic)==is_static for x in owner.MethodList)==1,
             "persistent_awake_wrong_core_method")
    for target,(owner,name,_,_,_) in SITES.items():
        need(type_name(at(t,"TypeDef",owner&0xffffff))==name,"persistent_awake_wrong_type")
        method=methods[target]
        edges=verify_caller(target,method)
        exact_body(md.game,methods,owner&0xffffff,target&0xffffff,"Awake","200001",
                   edges={i:edges[row["offset"]] for i,row in enumerate(method["instructions"])
                          if row["offset"] in edges})
    return receipt()
