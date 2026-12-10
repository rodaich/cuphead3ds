"""Verify the original normal plane death, not the StartDead path."""
from hashlib import sha256

try:
    from .cuphead_collision_layout import blob, table_name, type_name
    from .cuphead_arcade_player_death_proof import (
        CALLER as ARCADE, OWNER as ARCADE_OWNER, verify_route as verify_arcade,
    )
    from .cuphead_transform_list_proof import GAME, at, exact_body, exact_method
except ImportError:
    from cuphead_collision_layout import blob, table_name, type_name
    from cuphead_arcade_player_death_proof import (
        CALLER as ARCADE, OWNER as ARCADE_OWNER, verify_route as verify_arcade,
    )
    from cuphead_transform_list_proof import GAME, at, exact_body, exact_method

METHOD, OWNER=0x06004105,0x02000A99
WORLD, PROJECT, EFFECT_FIELD=0x233a30,0x233a35,0x040047a4
REVIVE_DELTA=0x167f3
BODY_SHA="a57cdee9c5b9f330c245e64605b2dabe592b93fa077f4f56b790974e67b7cd2f"


def need(ok,label):
    if not ok:
        raise ValueError(label)


def verify_plane_route(arcade,plane):
    verify_arcade(arcade)
    need(sha256(b"".join(i.get_bytes() for i in plane)).hexdigest()==BODY_SHA and len(plane)==len(arcade)+4,
         "plane_player_death_body_unverified")
    overrides={0x233a19:("ldfld",bytes.fromhex("7ba4470004")),0x233a45:("ldc.i4.1",b"\x17")}
    for src,dst in zip(arcade[:-1],plane[:-5]):
        expected=overrides.get(dst.offset,(src.opcode.name,src.get_bytes()))
        need(dst.offset==src.offset+0x20080 and (dst.opcode.name,dst.get_bytes())==expected,
             "plane_player_death_exact_factory_prefix_unverified")
    need(tuple((i.offset,i.opcode.name,getattr(i.operand,"value",None)) for i in plane[-5:])==
         ((0x233a73,"ldsfld",0x040042a4),(0x233a78,"ldc.i4.1",None),(0x233a79,"bne.un",None),
          (0x233a7e,"call",0x06003aea),(0x233a83,"ret",None)) and plane[-3].operand==0x233a83,
         "plane_player_death_paused_unpause_not_original")
    field=next(i for i in plane if i.offset==0x233a19)
    need(getattr(field.operand,"value",None)==EFFECT_FIELD,"plane_player_death_prefab_operand_unverified")


def prove_plane_player_death(md,game):
    t=md.game.net.mdtables
    cls=at(t,"TypeDef",OWNER&0xffffff)
    m=exact_method(t,OWNER&0xffffff,METHOD&0xffffff,"OnDeath","20010111ab20")
    need(type_name(cls)=="PlanePlayerController" and table_name(cls.Extends)=="TypeDef"
         and cls.Extends.row is at(t,"TypeDef",0x9d2) and type_name(cls.Extends.row)=="AbstractPlayerController"
         and m.Flags.mdReuseSlot and m.Flags.mdVirtual and not m.Flags.mdStatic and not m.Flags.mdAbstract
         and m.ImplFlags.miIL and m.ImplFlags.miManaged and game[METHOD]["assembly"]==GAME
         and game[METHOD].get("local_signature_hex")=="070112a824",
         "plane_player_death_original_slot_unverified")
    arcade,_=exact_body(md.game,game,ARCADE_OWNER&0xffffff,ARCADE&0xffffff,"OnDeath","20010111ab20")
    plane,_=exact_body(md.game,game,OWNER&0xffffff,METHOD&0xffffff,"OnDeath","20010111ab20")
    verify_plane_route(arcade,plane)
    field=at(t,"Field",EFFECT_FIELD&0xffffff)
    need(any(e.row is field for e in cls.FieldList) and str(field.Name)=="deathEffect"
         and not field.Flags.fdStatic and blob(field.Signature).hex()=="0612a824",
         "plane_player_death_original_prefab_field_unverified")
    return {"method":METHOD,"owner":OWNER,"world_site":WORLD,"project_site":PROJECT,
            "field":EFFECT_FIELD,"factory_flags":(1,1),"revive_delta":REVIVE_DELTA,
            "pause_site":0x233a73,"unpause_site":0x233a7e}
