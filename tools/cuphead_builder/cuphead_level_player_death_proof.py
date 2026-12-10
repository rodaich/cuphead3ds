"""Prove the original ground OnDeath world reads and reversed-gravity receiver."""
from hashlib import sha256

try:
    from .cuphead_collision_layout import blob, rows, table_name, type_name
    from .cuphead_transform_list_proof import GAME, at, exact_body, exact_method
except ImportError:
    from cuphead_collision_layout import blob, rows, table_name, type_name
    from cuphead_transform_list_proof import GAME, at, exact_body, exact_method

CALLER, OWNER = 0x06003D64, 0x02000A1D
CENTER_SLOT, CENTER_HANDLER = 0x06003B1F, 0x06003D5D
WORLD, Y_READ, Y_WRITE, PROJECT = (0x21d0ba,0x21d0ec),(0x21d0d3,0x21d0e1,0x21d0f4),0x21d101,0x21d119
CENTER, REVIVE_DELTA = 0x21d0d9, -0x129
BODY_SHA256 = "f9a447cef068b192244bfd372a7ef3ff7a6759af2e17ef9b901132c07e645355"
CENTER_SHA256 = "2b2708199961afaa2ec3beb0310d143ce2db74d2105d9f492ba66400a003027d"


def need(ok,label):
    if not ok:
        raise ValueError(label)


def digest(raw):
    return sha256(b"".join(i.get_bytes() for i in raw)).hexdigest()


def verify_death_route(raw):
    need(digest(raw)==BODY_SHA256,"level_player_death_body_unverified")
    sites={i.offset:i for i in raw}
    for site,op,target in (
        (0x21d0af,"call",0x06003b35),(0x21d0c6,"callvirt",0x06003d86),
        *((at,"callvirt",0x0a000170) for at in WORLD),
        *((at,"ldfld",0x0a0001a7) for at in Y_READ),
        (CENTER,"callvirt",CENTER_SLOT),(Y_WRITE,"stfld",0x0a0001a7),(PROJECT,"call",0x0a0001fd),
        (0x21d107,"ldfld",0x040044af),(0x21d12b,"callvirt",0x06003cab),
        (0x21d134,"ldvirtftn",0x06003b37),(0x21d13a,"newobj",0x06003b3c),
        (0x21d13f,"callvirt",0x06003cad),
        (0x21d147,"ldvirtftn",0x06003b3a),(0x21d14d,"newobj",0x06003b3c),
        (0x21d152,"callvirt",0x06003caf),
    ):
        ins=sites[site]
        need(ins.opcode.name==op and getattr(ins.operand,"value",None)==target,
             "level_player_death_source_path_unverified")
    need(sites[0x21d0cb].operand==0x21d106 and sites[0x21d15d].operand==0x21d167
         and sites[0x21d0fa].get_bytes()==b"\x22\x00\x00\x00\x40",
         "level_player_death_reversed_gravity_branch_unverified")


def prove_level_player_death(md,methods):
    table=md.game.net.mdtables
    base=at(table,"TypeDef",0x9d2)
    cls=at(table,"TypeDef",OWNER&0xffffff)
    need(type_name(cls)=="LevelPlayerController" and type_name(base)=="AbstractPlayerController"
         and table_name(cls.Extends)=="TypeDef" and cls.Extends.row is base,
         "level_player_death_receiver_unverified")
    source=exact_method(table,OWNER&0xffffff,CALLER&0xffffff,"OnDeath","20010111ab20")
    need(source.Flags.mdVirtual and source.Flags.mdReuseSlot and not source.Flags.mdAbstract
         and not source.Flags.mdStatic and source.ImplFlags.miManaged and source.ImplFlags.miIL
         and methods[CALLER]["assembly"]==GAME and methods[CALLER].get("local_signature_hex")=="070411211121112112a824",
         "level_player_death_method_unverified")
    raw,_=exact_body(md.game,methods,OWNER&0xffffff,CALLER&0xffffff,"OnDeath","20010111ab20")
    verify_death_route(raw)
    sig="20001121"
    decl=exact_method(table,0x9d2,CENTER_SLOT&0xffffff,"get_center",sig)
    impl=exact_method(table,OWNER&0xffffff,CENTER_HANDLER&0xffffff,"get_center",sig)
    for m,reused,owner in ((decl,False,base),(impl,True,cls)):
        f=m.Flags
        need(m.Rva and f.mdVirtual and f.mdNewSlot!=reused and f.mdReuseSlot==reused and f.mdPublic
             and f.mdSpecialName and not f.mdFinal and not f.mdStatic and not f.mdAbstract
             and m.ImplFlags.miManaged and m.ImplFlags.miIL
             and sum(str(e.row.Name)=="get_center" and blob(e.row.Signature).hex()==sig for e in owner.MethodList)==1,
             "level_player_center_slot_unverified")
    for mi in rows(table,"MethodImpl"):
        if mi.Class.row not in (base,cls):
            continue
        for edge in (mi.MethodDeclaration,mi.MethodBody):
            m=edge.row
            need(m is not None and not (str(m.Name)=="get_center" and blob(m.Signature).hex()==sig),
                 "level_player_center_explicit_slot_unverified")
    center,_=exact_body(md.game,methods,OWNER&0xffffff,CENTER_HANDLER&0xffffff,"get_center",sig)
    need(digest(center)==CENTER_SHA256,"level_player_center_body_unverified")
    return {"method":CALLER,"owner":OWNER,"world":WORLD,"y_read":Y_READ,"y_store":Y_WRITE,
            "project":PROJECT,"center_site":CENTER,"center_declaration":CENTER_SLOT,
            "center_method":CENTER_HANDLER,"revive_delta":REVIVE_DELTA}
