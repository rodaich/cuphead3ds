"""Pin the original closed pausable-child initialization and ordered AddChild."""
from hashlib import sha256

try:
    from .cuphead_collision_layout import blob, rows, table_name, type_name
    from .cuphead_pause_state_proof import CCTOR, OWNER, read_uses
    from .cuphead_playerdata_layout import signed_mscorlib
    from .cuphead_playerinventory_layout import verify_resize_inner
    from .cuphead_transform_list_growth_probe import exact_growth_bodies
    from .cuphead_transform_list_proof import CLR, GAME, at, exact_body, exact_method
except ImportError:
    from cuphead_collision_layout import blob, rows, table_name, type_name
    from cuphead_pause_state_proof import CCTOR, OWNER, read_uses
    from cuphead_playerdata_layout import signed_mscorlib
    from cuphead_playerinventory_layout import verify_resize_inner
    from cuphead_transform_list_growth_probe import exact_growth_bodies
    from cuphead_transform_list_proof import CLR, GAME, at, exact_body, exact_method

BASE, FIELD, ADD = 0x020009C8, 0x040042A6, 0x06003AE7
SPEC="1512050112a720"
CTOR_SHA="b76ca4cc70e13de75be9a057629cf54d9e45d4372863bb50c0ac2b2f05405dd8"
ADD_SHA="6196b38dffc0f3917da78362585e3a37005b5c24af09d50e59d1c42813d6b821"
READ_SITE, ADD_SITE, CTOR_SITE, PUBLISH_SITE=0x210993,0x210999,0x210b5c,0x210b61


def need(ok,label):
    if not ok:
        raise ValueError(label)


def verify_children_body(raw,kind):
    cctor=kind==CCTOR
    digest=sha256(b"".join(i.get_bytes() for i in raw)).hexdigest()
    need(digest==(CTOR_SHA if cctor else ADD_SHA),"pause_children_method_fingerprint_changed")
    expected=((CTOR_SITE,"newobj",0x0a000aac),(PUBLISH_SITE,"stsfld",FIELD),(0x210b66,"ret",None)) if cctor else (
              (READ_SITE,"ldsfld",FIELD),(0x210998,"ldarg.0",None),(ADD_SITE,"callvirt",0x0a000aa4),(0x21099e,"ret",None))
    need(tuple((i.offset,i.opcode.name,getattr(i.operand,"value",None)) for i in raw)==expected,
         "pause_children_ordered_store_or_argument_changed")


def verify_pausable_scope(md,tables,manager,pausable):
    parent=at(tables,"TypeDef",0x35c)
    link=parent.Extends
    need(type_name(manager)=="PauseManager" and type_name(pausable)=="AbstractPausableComponent" and
         not pausable.Flags.tdInterface and table_name(pausable.Extends)=="TypeDef" and
         pausable.Extends.row is parent and type_name(parent)=="AbstractMonoBehaviour" and
         table_name(link)=="TypeRef" and type_name(link.row)=="UnityEngine.MonoBehaviour",
         "pause_children_pausable_inheritance_scope_changed")
    core,mono_type,module=md.resolve_ref(tables,link.row)
    need(module=="UnityEngine.CoreModule" and mono_type is at(core,"TypeDef",0x79),
         "pause_children_pausable_unity_scope_changed")
    # Exact initialization before static method invocation is a different
    # ordering contract. Do not silently conflate it with beforefieldinit.
    need(manager.Flags.tdBeforeFieldInit,"pause_children_exact_type_initializer_barrier_required")


def prove_pause_children(md,game,mono):
    t=md.game.net.mdtables
    manager=at(t,"TypeDef",OWNER&0xffffff)
    field=at(t,"Field",FIELD&0xffffff)
    pausable=at(t,"TypeDef",BASE&0xffffff)
    verify_pausable_scope(md,t,manager,pausable)
    need(str(field.Name)=="children" and field.Flags.fdStatic and field.Flags.fdPrivate and
         not field.Flags.fdHasFieldRVA and not field.Flags.fdLiteral and not field.Flags.fdHasDefault and
         blob(field.Signature).hex()=="06"+SPEC and any(e.row is field for e in manager.FieldList),
         "pause_children_private_static_or_clr_initializer_scope_changed")
    need(not any(str(m.Name)=="children" and blob(m.Signature).hex()=="06"+SPEC and
                 getattr(getattr(m.Class,"row",None),"TypeName",None)=="PauseManager"
                 for m in rows(t,"MemberRef")),"pause_children_static_member_alias_unverified")
    uses=read_uses(md.game,t,FIELD)
    need(all(op in ("ldsfld","stsfld") for rows_ in uses.values() for _,op in rows_) and
         tuple((method,site) for method,refs in uses.items() for site,op in refs if op=="stsfld")==
         ((CCTOR,PUBLISH_SITE),),"pause_children_original_publish_or_address_unverified")
    for method,name,sig in ((CCTOR,".cctor","000001"),(ADD,"AddChild","00010112a720")):
        row=exact_method(t,OWNER&0xffffff,method&0xffffff,name,sig)
        need(game[method]["assembly"]==GAME and row.Flags.mdStatic and not row.Flags.mdVirtual
             and not row.Flags.mdAbstract and row.ImplFlags.miManaged and row.ImplFlags.miIL,
             "pause_children_source_method_unverified")
        raw,_=exact_body(md.game,game,OWNER&0xffffff,method&0xffffff,name,sig)
        verify_children_body(raw,method)
    for rid,name,sig in ((0xaac,".ctor","200001"),(0xaa4,"Add","2001011300")):
        member=at(t,"MemberRef",rid)
        need(table_name(member.Class)=="TypeSpec" and blob(member.Class.row.Signature).hex()==SPEC
             and str(member.Name)==name and blob(member.Signature).hex()==sig,
             "pause_children_closed_signed_member_unverified")
    signed_mscorlib(md,at(t,"TypeRef",1),"System.Collections.Generic.List`1")
    pe=md.load(md.directory/CLR)
    exact_growth_bodies(pe,mono)
    verify_resize_inner(pe,mono)
    return {"class":OWNER,"base":BASE,"field":FIELD,"closed":SPEC,"cctor":CCTOR,"add":ADD,
            "body_sha":(CTOR_SHA,ADD_SHA),"sites":(CTOR_SITE,PUBLISH_SITE,READ_SITE,ADD_SITE),
            "beforefieldinit":True,"covers_remove_or_event_dispatch":False}
