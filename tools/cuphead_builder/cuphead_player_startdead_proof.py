"""Link the original StartDead owner read and activation prefix to exact Unity icalls."""
from hashlib import sha256

try:
    from .cuphead_collision_layout import blob, table_name, type_name
    from .cuphead_transform_list_proof import GAME, at, exact_body, exact_method
except ImportError:
    from cuphead_collision_layout import blob, table_name, type_name
    from cuphead_transform_list_proof import GAME, at, exact_body, exact_method

METHOD=0x06003d66
TYPE=0x02000a1d
BODY_SHA256="e095a1d0befa95f347312c0b5dcaba89c9ecf3c5a4abc5ed41ed843e1a5e9828"
PREFIX=(
    (0x21d204,"ldarg.0",None),
    (0x21d205,"call",0x0a00015c),
    (0x21d20a,"ldc.i4.0",None),
    (0x21d20b,"callvirt",0x0a00015d),
)
ICALLS=(
    (0x15c,"UnityEngine.Component",0x28,"get_gameObject","20001249",0x360,"20001280f0"),
    (0x15d,"UnityEngine.GameObject",0x3c,"SetActive","20010102",0x489,"20010102"),
)


def need(ok,label):
    if not ok:
        raise ValueError(label)


def check_prefix(raw):
    need(tuple((i.offset,i.opcode.name,getattr(i.operand,"value",None)) for i in raw[:4])==PREFIX,
         "player_startdead_owner_activation_prefix_unverified")
    need(sha256(b"".join(i.get_bytes() for i in raw)).hexdigest()==BODY_SHA256,
         "player_startdead_original_body_unverified")


def prove_player_startdead(md,methods):
    t=md.game.net.mdtables
    method=exact_method(t,TYPE&0xffffff,METHOD&0xffffff,"StartDead","200001")
    need(type_name(at(t,"TypeDef",TYPE&0xffffff))=="LevelPlayerController"
         and methods[METHOD].get("assembly")==GAME and not method.Flags.mdVirtual
         and not method.Flags.mdStatic and method.ImplFlags.miManaged and method.ImplFlags.miIL,
         "player_startdead_method_identity_unverified")
    raw,_=exact_body(md.game,methods,TYPE&0xffffff,METHOD&0xffffff,"StartDead","200001")
    check_prefix(raw)
    for member,owner,owner_rid,name,sig,native_rid,native_sig in ICALLS:
        row=at(t,"MemberRef",member)
        need(str(row.Name)==name and blob(row.Signature).hex()==sig and table_name(row.Class)=="TypeRef",
             "player_startdead_original_unity_member_unverified")
        engine,defined,scope=md.resolve_ref(t,row.Class.row)
        need(scope=="UnityEngine.CoreModule" and at(engine,"TypeDef",owner_rid) is defined
             and type_name(defined)==owner,"player_startdead_original_unity_scope_unverified")
        native=exact_method(engine,owner_rid,native_rid,name,native_sig)
        need(native.ImplFlags.miInternalCall and not native.Rva and not native.Flags.mdVirtual
             and not native.Flags.mdStatic,"player_startdead_original_unity_icall_unverified")
    return {"method":METHOD,"owner":TYPE,"sites":(0x21d205,0x21d20b),"core":(0x06000360,0x06000489),
            "disabled":0,"covers_original_death_effect":False}
