"""Check the original controller's scoped call to Unity's native name setter."""
try:
    from .cuphead_collision_layout import blob, rows, table_name, type_name
    from .cuphead_transform_list_proof import at, exact_body, exact_method
    from .cuphead_player_levelinit_proof import DECLARATION, ROUTES, SIGNATURE
except ImportError:
    from cuphead_collision_layout import blob, rows, table_name, type_name
    from cuphead_transform_list_proof import at, exact_body, exact_method
    from cuphead_player_levelinit_proof import DECLARATION, ROUTES, SIGNATURE

CALL_SITE, CALL_MEMBER = 0x212199, 0x0A00042B
NAME_METHOD, OBJECT = 0x06000F90, 0xC3
CORE = "UnityEngine.CoreModule"


class PlayerObjectNameProofError(ValueError):
    pass


def need(ok, label):
    if not ok:
        raise PlayerObjectNameProofError(label)


def verify_setter(core, obj):
    setter=exact_method(core,OBJECT,NAME_METHOD&0xffffff,"set_name","2001010e")
    flags=setter.Flags
    impl=setter.ImplFlags
    need(type_name(obj)=="UnityEngine.Object" and at(core,"TypeDef",OBJECT) is obj
         and flags.mdPublic and flags.mdSpecialName and not flags.mdStatic and not flags.mdVirtual
         and not flags.mdAbstract and not flags.mdPinvokeImpl and not setter.Rva
         and impl.miInternalCall and impl.miManaged and not impl.miNative and not impl.miUnmanaged
         and sum(str(e.row.Name)=="set_name" and blob(e.row.Signature)==b"\x20\x01\x01\x0e"
                 for e in obj.MethodList)==1,
         "player_object_name_wrong_native_setter")


def prove_original_controller_object_name(md, game_methods):
    tables=md.game.net.mdtables
    need(len(rows(tables,"Assembly"))==1 and str(rows(tables,"Assembly")[0].Name)=="Assembly-CSharp",
         "player_object_name_wrong_game")
    raw,_=exact_body(md.game,game_methods,0x9d2,DECLARATION&0xffffff,"LevelInit",SIGNATURE,
                     edges={7:CALL_MEMBER})
    need(raw[7].opcode.name=="call" and raw[7].offset==CALL_SITE
         and tuple(i.opcode.name for i in raw[3:8])==
         ("ldarg.0","ldarga.s","constrained.","callvirt","call"),
         "player_object_name_wrong_callsite")
    ref=at(tables,"MemberRef",CALL_MEMBER&0xffffff)
    need(str(ref.Name)=="set_name" and blob(ref.Signature)==b"\x20\x01\x01\x0e"
         and table_name(ref.Class)=="TypeRef", "player_object_name_wrong_member")
    core, obj, scope=md.resolve_ref(tables,ref.Class.row)
    need(scope==CORE,"player_object_name_wrong_core_module")
    verify_setter(core,obj)

    base=at(tables,"TypeDef",0x9d2)
    chain=((0x9c8,"AbstractPausableComponent"),(0x35c,"AbstractMonoBehaviour"))
    cur=base
    for rid,title in chain:
        parent=at(tables,"TypeDef",rid)
        need(table_name(cur.Extends)=="TypeDef" and cur.Extends.row is parent
             and type_name(parent)==title,"player_object_name_wrong_game_hierarchy")
        cur=parent
    need(table_name(cur.Extends)=="TypeRef","player_object_name_wrong_mono_scope")
    mono_scope,mono,mono_module=md.resolve_ref(tables,cur.Extends.row)
    need(mono_scope is core and mono_module==CORE and mono is at(core,"TypeDef",0x79)
         and type_name(mono)=="UnityEngine.MonoBehaviour","player_object_name_wrong_mono_inheritance")
    cur=mono
    for rid,title in ((0x1e,"UnityEngine.Behaviour"),(0x28,"UnityEngine.Component"),(OBJECT,"UnityEngine.Object")):
        parent=at(core,"TypeDef",rid)
        need(table_name(cur.Extends)=="TypeDef" and cur.Extends.row is parent
             and type_name(parent)==title,"player_object_name_wrong_engine_hierarchy")
        cur=parent
    for token,(title,_,_) in ROUTES.items():
        concrete=at(tables,"TypeDef",token&0xffffff)
        need(type_name(concrete)==title and table_name(concrete.Extends)=="TypeDef"
             and concrete.Extends.row is base,"player_object_name_wrong_receiver")

    return {"caller":DECLARATION,"site":CALL_SITE,"member":CALL_MEMBER,"engine":NAME_METHOD}
