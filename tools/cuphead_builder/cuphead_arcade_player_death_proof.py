"""Authenticate ArcadePlayerController.OnDeath's plane-independent effect route."""
from hashlib import sha256

try:
    from .cuphead_collision_layout import blob, table_name, type_name
    from .cuphead_transform_list_proof import GAME, at, exact_body, exact_method
except ImportError:
    from cuphead_collision_layout import blob, table_name, type_name
    from cuphead_transform_list_proof import GAME, at, exact_body, exact_method

CALLER, OWNER = 0x06003B90, 0x020009DD
PREFAB_FIELD = 0x04004317
WORLD, PROJECT, FACTORY = 0x2139b0, 0x2139b5, 0x2139c7
REVIVE_DELTA = -0x988d
BODY_SHA256 = "cf2c3d81a2cf80feaa32fb88110ae4e3cc650c48e442d1c686b33a09be93a10e"


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def verify_route(raw):
    need(sha256(b"".join(i.get_bytes() for i in raw)).hexdigest()==BODY_SHA256,
         "arcade_player_death_fingerprint_unverified")
    by_offset={i.offset:(i.opcode.name,getattr(i.operand,"value",None)) for i in raw}
    for site,op,tok in (
        (0x213993,"call",0x06003b35),(0x213999,"ldfld",PREFAB_FIELD),
        (WORLD,"callvirt",0x0a000170),(PROJECT,"call",0x0a0001fd),
        (0x2139c5,"ldc.i4.0",None),(0x2139c6,"ldc.i4.1",None),(FACTORY,"callvirt",0x06003cab),
        (0x2139d0,"ldvirtftn",0x06003b37),(0x2139d6,"newobj",0x06003b3c),
        (0x2139db,"callvirt",0x06003cad),
        (0x2139e3,"ldvirtftn",0x06003b3a),(0x2139e9,"newobj",0x06003b3c),
        (0x2139ee,"callvirt",0x06003caf),
    ):
        need(by_offset.get(site)==(op,tok),"arcade_player_death_route_unverified")


def prove_arcade_player_death(md,methods):
    table=md.game.net.mdtables
    cls=at(table,"TypeDef",OWNER&0xffffff)
    m=exact_method(table,OWNER&0xffffff,CALLER&0xffffff,"OnDeath","20010111ab20")
    need(type_name(cls)=="ArcadePlayerController" and table_name(cls.Extends)=="TypeDef"
         and cls.Extends.row is at(table,"TypeDef",0x9d2) and type_name(cls.Extends.row)=="AbstractPlayerController"
         and m.Flags.mdReuseSlot and m.Flags.mdVirtual and not m.Flags.mdStatic and not m.Flags.mdAbstract
         and m.ImplFlags.miIL and m.ImplFlags.miManaged and methods[CALLER]["assembly"]==GAME
         and methods[CALLER].get("local_signature_hex")=="070112a824","arcade_player_death_scope_unverified")
    raw,_=exact_body(md.game,methods,OWNER&0xffffff,CALLER&0xffffff,"OnDeath","20010111ab20")
    verify_route(raw)
    field=at(table,"Field",PREFAB_FIELD&0xffffff)
    need(any(e.row is field for e in cls.FieldList) and str(field.Name)=="deathEffect"
         and not field.Flags.fdStatic and blob(field.Signature).hex()=="0612a824",
         "arcade_player_death_field_unverified")
    return {"method":CALLER,"owner":OWNER,"world_site":WORLD,"project_site":PROJECT,
            "field":PREFAB_FIELD,"factory_flags":(0,1),"revive_delta":REVIVE_DELTA}
