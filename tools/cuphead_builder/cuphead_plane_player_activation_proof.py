"""Authenticate the exact authored plane sprite ownership/activation calls."""
from hashlib import sha256

try:
    from .cuphead_collision_layout import blob, table_name, type_name
    from .cuphead_transform_list_proof import GAME, at, exact_body, exact_method
except ImportError:
    from cuphead_collision_layout import blob, table_name, type_name
    from cuphead_transform_list_proof import GAME, at, exact_body, exact_method

METHOD, OWNER = 0x060040B8, 0x02000A91
BODY_SHA256 = "903cf82611e6c6d6d6323e29bbeb30194f25f95f57256663c9f9886563d7414b"
SITES = ((0x231470, 0x231476, 0x04004764, 0),
         (0x231481, 0x231487, 0x04004765, 0),
         (0x231492, 0x231498, 0x04004766, 0),
         (0x2314b2, 0x2314b8, 0x04004775, 1))
CALL_GET, CALL_SET = 0x0A00015C, 0x0A00015D
NATIVE_GET, NATIVE_SET = 0x06000360, 0x06000489


def need(ok,label):
    if not ok:
        raise ValueError(label)


def check_activation_body(raw):
    need(sha256(b"".join(i.get_bytes() for i in raw)).hexdigest()==BODY_SHA256,
         "plane_player_activation_fingerprint_unverified")
    positions={int(i.offset):n for n,i in enumerate(raw)}
    for get_at,set_at,field,value in SITES:
        n=positions[get_at]
        need(tuple((i.opcode.name,getattr(i.operand,"value",None)) for i in raw[n-2:n+3])==
             (("ldarg.0",None),("ldfld",field),("callvirt",CALL_GET),
              (f"ldc.i4.{value}",None),("callvirt",CALL_SET))
             and raw[n+2].offset==set_at,"plane_player_activation_wrong_site")


def prove_plane_player_activation(md,methods):
    game=md.game.net.mdtables
    cls=at(game,"TypeDef",OWNER&0xffffff)
    method=exact_method(game,OWNER&0xffffff,METHOD&0xffffff,"LevelInit","200001")
    need(type_name(cls)=="PlanePlayerAnimationController"
         and methods[METHOD].get("assembly")==GAME and not method.Flags.mdStatic
         and not method.Flags.mdVirtual and method.ImplFlags.miIL and method.ImplFlags.miManaged,
         "plane_player_activation_wrong_caller")
    raw,_=exact_body(md.game,methods,OWNER&0xffffff,METHOD&0xffffff,"LevelInit","200001")
    check_activation_body(raw)
    for (_,_,token,_),name in zip(SITES,("cuphead","mugman","chalice","playerSprite")):
        field=at(game,"Field",token&0xffffff)
        need(any(x.row is field for x in cls.FieldList) and str(field.Name)==name
             and not field.Flags.fdStatic and blob(field.Signature).hex()=="06120d",
             "plane_player_activation_wrong_transform_field")

    transform_ref=at(game,"TypeRef",3)
    core,transform,scope=md.resolve_ref(game,transform_ref)
    need(scope=="UnityEngine.CoreModule" and transform is at(core,"TypeDef",0xe9)
         and type_name(transform)=="UnityEngine.Transform","plane_player_activation_wrong_transform_scope")
    component=at(core,"TypeDef",0x28)
    gameobject=at(core,"TypeDef",0x3c)
    need(table_name(transform.Extends)=="TypeDef" and transform.Extends.row is component,
         "plane_player_activation_wrong_component_inheritance")
    for member,name,sig,decl,type_rid,owner,native,native_sig in (
        (CALL_GET,"get_gameObject","20001249",component,0x28,"UnityEngine.Component",NATIVE_GET,"20001280f0"),
        (CALL_SET,"SetActive","20010102",gameobject,0x3c,"UnityEngine.GameObject",NATIVE_SET,"20010102"),
    ):
        row=at(game,"MemberRef",member&0xffffff)
        need(str(row.Name)==name and blob(row.Signature).hex()==sig and table_name(row.Class)=="TypeRef",
             "plane_player_activation_wrong_member")
        linked,actual,scope=md.resolve_ref(game,row.Class.row)
        need(linked is core and actual is decl and scope=="UnityEngine.CoreModule" and type_name(actual)==owner,
             "plane_player_activation_wrong_engine_scope")
        if member==CALL_SET:
            need(row.Class.row is at(game,"TypeRef",0x12),"plane_player_activation_wrong_gameobject_type")
        m=exact_method(core,type_rid,native&0xffffff,name,native_sig)
        need(not m.Rva and m.Flags.mdPublic and not m.Flags.mdAbstract and not m.Flags.mdVirtual
             and not m.Flags.mdStatic and m.ImplFlags.miInternalCall and m.ImplFlags.miManaged,
             "plane_player_activation_unverified_native_method")
    return {"caller":METHOD,"owner":OWNER,"sites":SITES,"engine":(NATIVE_GET,NATIVE_SET)}
