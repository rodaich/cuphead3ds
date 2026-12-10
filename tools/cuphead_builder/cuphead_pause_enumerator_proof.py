"""Authenticate the signed Mono List<T>.Enumerator operations in Pause/Unpause."""
from hashlib import sha256

try:
    from .cuphead_collision_layout import blob, rows, table_name, type_name
    from .cuphead_levels_values_proof import exact_body_with_eh, signed_member
    from .cuphead_pause_state_proof import PAUSE, UNPAUSE
    from .cuphead_playerdata_layout import signed_mscorlib
    from .cuphead_transform_list_proof import CLR, LIST, at, exact_body, exact_method, same_assembly
except ImportError:
    from cuphead_collision_layout import blob, rows, table_name, type_name
    from cuphead_levels_values_proof import exact_body_with_eh, signed_member
    from cuphead_pause_state_proof import PAUSE, UNPAUSE
    from cuphead_playerdata_layout import signed_mscorlib
    from cuphead_transform_list_proof import CLR, LIST, at, exact_body, exact_method, same_assembly

ENUM=0x10f
LIST_SPEC, ENUM_SPEC="15128438011300","1511843c011300"
CLOSED_ENUM, CLOSED_LIST="1511825d0112a720","1512050112a720"
FACTORY, CTOR, DISPOSE, VALIDATE, NEXT, VALUE=0xd3d,0xd5e,0xd61,0xd62,0xd63,0xd64
METHODS=(
    (LIST,FACTORY,"GetEnumerator","20001511843c011300","4de53d7a5b097c21bc932cec00cea454f61efd065bfd58d4ea903b38a4694e92"),
    (ENUM,CTOR,".ctor","20010115128438011300","f94549b2fc75481a3bb6f092aed8a42a4aabcb5ef6e5d74b3c73e82189fcaac3"),
    (ENUM,DISPOSE,"Dispose","200001","36eeeacf5b47bc75511c6f5858b57afc7ae539532e2c6901b43c3f3f13425a0e"),
    (ENUM,VALIDATE,"VerifyState","200001","8afcb5234655c62253b7819183c3a85e7e843e8b89f7d761c626a16388c512fe"),
    (ENUM,NEXT,"MoveNext","200002","15ce9a6b8523574d9c95ffd8d81f875cd1f691f84173a3fce95d504b697131ae"),
    (ENUM,VALUE,"get_Current","20001300","e6bc93381c889c8f6f64abf4f1f133fced40ccd6a94bd9d582fb10b7d7cdc006"),
)
CALLERS={
    PAUSE:(0x2109ed,0x2109fa,0x210a08,0x210a19,0x210a1f),
    UNPAUSE:(0x210a6e,0x210a7b,0x210a89,0x210a9a,0x210aa0),
}
GAME_METHODS=(0x0a000aa7,0x0a000aa8,0x0a000aa9,0x1b0002a5,0x0a00016b)


def need(ok, label):
    if not ok:
        raise ValueError(label)


def verify_mono_byte_shape(raw,rid):
    expected=next(digest for _,method,_,_,digest in METHODS if method==rid)
    need(sha256(b"".join(i.get_bytes() for i in raw)).hexdigest()==expected,
         "pause_enumerator_original_signed_mono_body_unverified")


def verify_caller_uses(raw,caller):
    sites={i.offset:(i.opcode.name,getattr(i.operand,"value",None)) for i in raw}
    need(tuple(sites.get(x) for x in CALLERS[caller])==tuple(zip(
         ("callvirt","call","call","constrained.","callvirt"),GAME_METHODS)),
         "pause_enumerator_exact_original_iteration_or_finally_site_unverified")


def closed_members(t, rows_):
    for rid,owner,name,sig in rows_:
        m=at(t,"MemberRef",rid)
        need(str(m.Name)==name and blob(m.Signature).hex()==sig and table_name(m.Class)=="TypeSpec"
             and blob(m.Class.row.Signature).hex()==owner,"pause_enumerator_closed_member_unverified")


def prove_pause_child_enumerator(md,game,mono_methods):
    tables=md.game.net.mdtables
    signed_mscorlib(md,at(tables,"TypeRef",1),"System.Collections.Generic.List`1")
    mono=md.load(md.directory/CLR)
    clr=mono.net.mdtables
    assembly=at(clr,"Assembly",1)
    enumerator,decl=at(clr,"TypeDef",ENUM),at(clr,"TypeDef",LIST)
    need(type_name(enumerator)=="Enumerator" and enumerator.Flags.tdSequentialLayout
         and not enumerator.Flags.tdExplicitLayout and enumerator.Flags.tdSealed
         and table_name(enumerator.Extends)=="TypeDef" and type_name(enumerator.Extends.row)=="System.ValueType"
         and any(x.NestedClass.row is enumerator and x.EnclosingClass.row is decl for x in rows(clr,"NestedClass"))
         and [x.Number for x in rows(clr,"GenericParam") if getattr(x.Owner,"row",None) is enumerator]==[0]
         and not any(x.Parent.row is enumerator for x in rows(clr,"ClassLayout"))
         and len(enumerator.FieldList)==4,"pause_enumerator_owner_or_layout_unverified")
    for edge,(rid,name,sig) in zip(enumerator.FieldList,((0x383,"l","06"+LIST_SPEC),(0x384,"next","0608"),
                                                      (0x385,"ver","0608"),(0x386,"current","061300"))):
        field=edge.row
        need(field is at(clr,"Field",rid) and str(field.Name)==name and blob(field.Signature).hex()==sig
             and not field.Flags.fdStatic and not field.Flags.fdHasFieldRVA,"pause_enumerator_field_layout_unverified")
    closed_members(clr,(
        (0x11c,ENUM_SPEC,".ctor","200101"+LIST_SPEC),
        (0x130,ENUM_SPEC,"l","06"+LIST_SPEC),(0x131,ENUM_SPEC,"ver","0608"),
        (0x133,ENUM_SPEC,"VerifyState","200001"),(0x134,ENUM_SPEC,"next","0608"),
        (0x135,ENUM_SPEC,"current","061300"),
        (0x103,LIST_SPEC,"_version","0608"),(0xf7,LIST_SPEC,"_size","0608"),(0xf2,LIST_SPEC,"_items","061d1300"),
    ))
    for owner,rid,name,sig,_ in METHODS:
        m=exact_method(clr,owner,rid,name,sig)
        need(m.Rva and m.ImplFlags.miManaged and m.ImplFlags.miIL and not m.Flags.mdAbstract and not m.Flags.mdStatic
             and (rid not in (DISPOSE,NEXT,VALUE) or
                  m.Flags.mdVirtual and m.Flags.mdFinal and m.Flags.mdNewSlot and m.Flags.mdPublic),
             "pause_enumerator_original_mono_method_flags_unverified")
        raw,_=exact_body(mono,mono_methods,owner,rid,name,sig)
        verify_mono_byte_shape(raw,rid)
    disp=exact_method(clr,ENUM,DISPOSE,"Dispose","200001")
    disposable=at(clr,"TypeDef",0x19)
    generic=at(clr,"TypeDef",0x1a)
    need(type_name(disposable)=="System.IDisposable" and type_name(generic)=="System.Collections.Generic.IEnumerator`1",
         "pause_enumerator_dispose_interface_unverified")
    direct=[e.Interface for e in rows(clr,"InterfaceImpl") if e.Class.row is enumerator]
    inherited=[e.Interface for e in rows(clr,"InterfaceImpl") if e.Class.row is generic]
    def is_disposable(i):
        return table_name(i)=="TypeDef" and i.row is disposable
    need(any(is_disposable(i) for i in direct) or (
        any(table_name(i)=="TypeSpec" and blob(i.row.Signature).hex()=="151268011300" for i in direct)
        and any(is_disposable(i) for i in inherited)),"pause_enumerator_disposable_slot_unverified")
    dispose_decls=[e.row for e in disposable.MethodList
                   if str(e.row.Name)=="Dispose" and blob(e.row.Signature).hex()=="200001"]
    need(len(dispose_decls)==1 and dispose_decls[0].Flags.mdVirtual
         and dispose_decls[0].Flags.mdAbstract,"pause_enumerator_dispose_interface_method_unverified")
    for impl in rows(clr,"MethodImpl"):
        if impl.Class.row is enumerator and str(impl.MethodDeclaration.row.Name).endswith("Dispose"):
            need(impl.MethodBody.row is disp,"pause_enumerator_dispose_explicit_redirect_unverified")
    closed_members(tables,(
        (0xaa7,CLOSED_LIST,"GetEnumerator","20001511825d011300"),
        (0xaa8,CLOSED_ENUM,"get_Current","20001300"),(0xaa9,CLOSED_ENUM,"MoveNext","200002"),
    ))
    enum_ref=at(tables,"TypeRef",0x97)
    need(str(enum_ref.TypeName)=="Enumerator" and table_name(enum_ref.ResolutionScope)=="TypeRef"
         and enum_ref.ResolutionScope.row is at(tables,"TypeRef",1)
         and same_assembly(enum_ref.ResolutionScope.row.ResolutionScope,assembly,"mscorlib")
         and blob(at(tables,"TypeSpec",0x2a5).Signature).hex()==CLOSED_ENUM,
         "pause_enumerator_original_closed_value_type_unverified")
    signed_member(tables,assembly,0x16b,"System.IDisposable","Dispose","200001")
    unpause_region=None
    for caller,name in ((PAUSE,"Pause"),(UNPAUSE,"Unpause")):
        raw=exact_body_with_eh(md.game,game,0x9ca,caller&0xffffff,name,"000001")
        verify_caller_uses(raw,caller)
        if caller==UNPAUSE:
            unpause_region=verify_unpause_region(game[UNPAUSE],raw)
    return {"closed_type":CLOSED_ENUM,"bytes":16,"align":4,"offsets":(0,4,8,12),
            "constructor":0x06000000|CTOR,"move_next":0x06000000|NEXT,
            "typed_current":0x06000000|VALUE,"dispose":0x06000000|DISPOSE,
            "eof_next":0xffffffff,"current_survives_eof_and_disposal":True,
            "scoped_sites":CALLERS,"covers_exception_dispatch":False,
            "unpause_region":unpause_region}

UNPAUSE_SHA="6b3cef0b7c753dbcf52ca1628077575e5a92740a12491892911adbd86a354d93"
UNPAUSE_LOCAL="070212a7201511825d0112a720"
UNPAUSE_FINALLY=[{"handler_type":"2","try_start":44,"try_end":80,"handler_start":80,"handler_end":94}]


def verify_unpause_region(record,raw):
    """No unscoped EH lowering; recognize exactly the protected Unpause loop."""
    need(record.get("local_signature_hex")==UNPAUSE_LOCAL
         and record.get("exception_handlers")==UNPAUSE_FINALLY
         and sha256(b"".join(i.get_bytes() for i in raw)).hexdigest()==UNPAUSE_SHA,
         "unpause_exact_original_protected_region_unverified")
    verify_caller_uses(raw,UNPAUSE)
    return {"owner":0x020009ca,"method":UNPAUSE,"body_sha256":UNPAUSE_SHA,
            "try":(0x210a74,0x210a98),"finally":(0x210a98,0x210aa6),"leave":0x210aa6,
            "on_unpause":(0x210a82,0x06003ae0),"set_children":(0x210aa7,0x06003aec),
            "covers_complete_unpause":False}
