"""Bind only the original camera LevelInit bytecode, layouts and engine reads."""
from hashlib import sha256

try:
    from .cuphead_collision_layout import blob, table_name, type_name
    from .cuphead_transform_list_proof import GAME, CORE, at, exact_body, exact_method
    from .cuphead_player_support_layout import CAMERA, layout_from_metadata
except ImportError:
    from cuphead_collision_layout import blob, table_name, type_name
    from cuphead_transform_list_proof import GAME, CORE, at, exact_body, exact_method
    from cuphead_player_support_layout import CAMERA, layout_from_metadata

ROOT, GETTER, RECT_FIELD = 0x06004228, 0x06000956, "0x040048a5"
BODY = "2ddd95ccdd9e2f22e0641596265431f3eb2afe7da651eb533becb94408f7808a"
ROOT_EDGES = {2:0x0100003f,4:0x040048a5,6:0x040048a5,8:GETTER,9:0x0a000170,
              12:0x0a00019b,15:0x0a0009f7,17:0x040048a5,19:0x0a000b12,
              21:0x040048a5,23:GETTER,24:0x0a000170,27:0x0a0001a7,
              30:0x0a0009f8,32:0x040048a5,34:0x0a000b13}
SETTERS = (
    (0x9f7,0x156e,"set_x",0x794,"m_XMin"),
    (0xb12,0x157a,"set_width",0x796,"m_Width"),
    (0x9f8,0x1570,"set_y",0x795,"m_YMin"),
    (0xb13,0x157c,"set_height",0x797,"m_Height"),
)


def need(ok,reason):
    if not ok:
        raise ValueError(reason)


def verify_record(row):
    ins=row.get("instructions") or ()
    need(tuple(row.get(k) for k in ("assembly","declaring_type_token","type","name","signature_hex",
                                    "is_static","is_virtual","local_signature_hex","exception_handlers"))
         ==(GAME,CAMERA,"PlayerCameraController","LevelInit","200001",False,False,"07031180fd11211121",[])
         and len(ins)==36 and all(type(i.get("bytes")) is str for i in ins)
         and sha256(bytes.fromhex("".join(i["bytes"] for i in ins))).hexdigest()==BODY,
         "player_camera_levelinit_original_body")


def prove(md, game, core):
    """Return private authoritative slots and a scoped IL receipt, no runtime state."""
    verify_record(game[ROOT])
    t=md.game.net.mdtables
    cls=at(t,"TypeDef",0xac3)
    m=exact_method(t,0xac3,0x4228,"LevelInit","200001")
    need(type_name(cls)=="PlayerCameraController" and not m.Flags.mdStatic and not m.Flags.mdVirtual,
         "player_camera_levelinit_method")
    exact_body(md.game,game,0xac3,0x4228,"LevelInit","200001",edges=ROOT_EDGES)
    # Preserve the managed AbstractMonoBehaviour cache path. It is lowered as
    # the real dependency, not substituted by independently asking for a Transform.
    exact_body(md.game,game,0x35c,0x956,"get_transform","2000120d",
               "ldarg.0 ldfld brtrue ldarg.0 ldarg.0 call stfld ldarg.0 ldc.i4.1 stfld ldarg.0 ldfld ret",
               {1:0x0400142a,5:0x06000955,6:0x04001429,9:0x0400142a,11:0x04001429},{2:10})
    exact_body(md.game,game,0x35c,0x955,"get_baseTransform","2000120d",
               "ldarg.0 call ret",{1:0x0a00017f})
    cp=md.load(md.directory/CORE)
    engine=cp.net.mdtables

    def linked(member, owner, name, signature):
        r=at(t,"MemberRef",member)
        need(table_name(r.Class)=="TypeRef" and str(r.Name)==name and blob(r.Signature).hex()==signature,
             "player_camera_levelinit_member")
        e, cls, lib=md.resolve_ref(t,r.Class.row)
        need(e is engine and cls is at(engine,"TypeDef",owner) and lib==CORE[:-4],
             "player_camera_levelinit_engine_scope")

    linked(0x17f,0x28,"get_transform","2000120d")
    c=exact_method(engine,0x28,0x35f,"get_transform","20001283a4")
    need(c.ImplFlags.miInternalCall and not c.Rva and not c.Flags.mdStatic,
         "player_camera_levelinit_engine_transform_source")
    linked(0x170,0xe9,"get_position","20001121")
    exact_body(cp,core,0xe9,0x113a,"get_position","20001181c0",
               "nop ldarg.0 ldloca.s call ldloc.0 stloc.1 br ldloc.1 ret",{3:0x0600113c},{6:7})
    pos=exact_method(engine,0xe9,0x113c,"INTERNAL_get_position","200101101181c0")
    need(pos.ImplFlags.miInternalCall and not pos.Rva and not pos.Flags.mdStatic,
         "player_camera_levelinit_engine_position_source")
    for member,rid,name,storage,field in SETTERS:
        linked(member,0x1d0,name,"2001010c")
        exact_body(cp,core,0x1d0,rid,name,"2001010c",
                   "nop ldarg.0 ldarg.1 stfld ret",{3:0x04000000|storage})
        raw=at(engine,"Field",storage)
        need(str(raw.Name)==field and blob(raw.Signature)==b"\x06\x0c" and not raw.Flags.fdStatic
             and any(e.row is raw for e in at(engine,"TypeDef",0x1d0).FieldList),
             "player_camera_levelinit_rect_storage")
    for member,name in ((0x19b,"x"),(0x1a7,"y")):
        # Resolve Vector3 from the MemberRef, and use its proved storage order
        # instead of assuming stable global Field RID numbering.
        linked(member,0x70,name,"060c")
    vec=at(engine,"TypeDef",0x70)
    need(type_name(vec)=="UnityEngine.Vector3" and
         [(str(f.row.Name),blob(f.row.Signature)) for f in vec.FieldList if not f.row.Flags.fdStatic]
         ==[(x,b"\x06\x0c") for x in ("x","y","z")] and md.value_layout(engine,vec)[:3]==(12,4,()),
         "player_camera_levelinit_vector3_layout")
    layout=layout_from_metadata(md,sha256(bytes(md.game.__data__)).hexdigest(),CAMERA)
    field=layout["fields"][RECT_FIELD]
    need((field["owner"],field["symbol"],field["signature_hex"])
         ==("PlayerCameraController","PlayerCameraController::rect","061180fd"),
         "player_camera_levelinit_field")
    return dict(method=ROOT,managed_getter=GETTER,field=RECT_FIELD,
                position_reads=(0x239eeb,0x239f1f)),layout
