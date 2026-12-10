"""Authenticate the plane-specific use of the existing StartDead engine bridges."""
from hashlib import sha256

try:
    from .cuphead_collision_layout import blob, table_name, type_name
    from .cuphead_player_startdead_proof import METHOD as GROUND, TYPE as GROUND_OWNER, check_prefix
    from .cuphead_transform_list_proof import GAME, at, exact_body, exact_method
except ImportError:
    from cuphead_collision_layout import blob, table_name, type_name
    from cuphead_player_startdead_proof import METHOD as GROUND, TYPE as GROUND_OWNER, check_prefix
    from cuphead_transform_list_proof import GAME, at, exact_body, exact_method

METHOD, OWNER, DELTA = 0x06004107, 0x02000A99, 0x168c4
BODY_SHA256 = "b94f671e7f43bf39c92687869db805e6cfef3f73e638497836177ea04099c81d"
DEATH_FIELD = 0x040047A4
DEATH_FIELD_LOAD, PLANE_FLAG_LOAD = 0x233af4, 0x233b16


def need(ok,label):
    if not ok:
        raise ValueError(label)


def verify_homology(ground, plane):
    need(len(ground)==len(plane)==42 and
         sha256(b"".join(i.get_bytes() for i in plane)).hexdigest()==BODY_SHA256,
         "plane_startdead_original_body_unverified")
    replacements={
        DEATH_FIELD_LOAD:("ldfld",bytes.fromhex("7ba4470004")),
        PLANE_FLAG_LOAD:("ldc.i4.1",b"\x17"),
    }
    for src,dst in zip(ground,plane):
        expected=replacements.get(dst.offset,(src.opcode.name,src.get_bytes()))
        need(dst.offset==src.offset+DELTA and (dst.opcode.name,dst.get_bytes())==expected,
             "plane_startdead_original_homology_unverified")
    framed={i.offset:i for i in plane}
    need(getattr(framed[DEATH_FIELD_LOAD].operand,"value",None)==DEATH_FIELD,
         "plane_startdead_original_field_operand_unverified")


def prove_plane_player_startdead(md,methods):
    tables=md.game.net.mdtables
    signature="200001"
    source=exact_method(tables,OWNER&0xffffff,METHOD&0xffffff,"StartDead",signature)
    cls=at(tables,"TypeDef",OWNER&0xffffff)
    register=methods[METHOD]
    need(type_name(cls)=="PlanePlayerController" and table_name(cls.Extends)=="TypeDef"
         and cls.Extends.row is at(tables,"TypeDef",0x9d2)
         and type_name(cls.Extends.row)=="AbstractPlayerController"
         and register.get("assembly")==GAME and register.get("local_signature_hex")=="0702112112a824"
         and not source.Flags.mdStatic and not source.Flags.mdVirtual and source.ImplFlags.miIL
         and source.ImplFlags.miManaged,"plane_startdead_original_receiver_unverified")
    ground,_=exact_body(md.game,methods,GROUND_OWNER&0xffffff,GROUND&0xffffff,"StartDead",signature)
    check_prefix(ground)
    plane,_=exact_body(md.game,methods,OWNER&0xffffff,METHOD&0xffffff,"StartDead",signature)
    verify_homology(ground,plane)
    field=at(tables,"Field",DEATH_FIELD&0xffffff)
    effect=at(tables,"TypeDef",0xa09)
    need(any(e.row is field for e in cls.FieldList) and str(field.Name)=="deathEffect"
         and not field.Flags.fdStatic and blob(field.Signature).hex()=="0612a824"
         and type_name(effect)=="PlayerDeathEffect","plane_startdead_original_prefab_field_unverified")
    return {"method":METHOD,"owner":OWNER,"site_delta":DELTA,"death_effect_field":DEATH_FIELD,
            "factory_plane_flag":True,"requires_ground_shared_engine_and_slot_proofs":True}
