"""Verify signed Mono's closed List<Int32>.Remove path without executing it."""
from hashlib import sha256

try:
    from .cuphead_collision_layout import blob, identity, rows, table_name, type_name
    from .cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
    from .cuphead_transform_list_proof import (ARRAY, CLR, COMPARER, LIST, at, check_generic_local,
        exact_body, exact_method, mono_member, resolves_local_method, verify_mono)
except ImportError:
    from cuphead_collision_layout import blob, identity, rows, table_name, type_name
    from cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
    from cuphead_transform_list_proof import (ARRAY, CLR, COMPARER, LIST, at, check_generic_local,
        exact_body, exact_method, mono_member, resolves_local_method, verify_mono)

INT32, EQUATABLE, GENERIC_COMPARER = 0x06, 0x0e, 0x108
CLOSED = "1512050108"
BODY_SHA256 = {
    0x0432:"205d7016edc1d52f61a0bfdddfb4fb053fa87936646340f2ed13176960ffe711",
    0x0436:"dd5fd7b7ae999cf202b17b1a4d2e2bd70765a4a53510e01d9c1f3693f26c93bc",
    0x0513:"378611fa3cea0ee71b16be4949516d957f841f688499bada2f1300f366b0823c",
    0x0ce8:"47668ed22ae0e349f1406416b7889d8e7cf22b6988e24a15cf1c8c4123a50083",
    0x0d42:"3605f9bc1c7388e9400dca553fc2320d8ed8ae9f5ea6164298904227f01159f0",
}
COPY_HANDLERS = [(439,456,456,523),(312,329,329,396)]


class PuzzleListRemoveProofError(ValueError):
    """Fixed labels only."""


def need(ok, label):
    if not ok:
        raise PuzzleListRemoveProofError(label)


def bytes_match(rid, parts):
    need(sha256(b"".join(parts)).hexdigest()==BODY_SHA256[rid],
         "puzzle_remove_mono_body_digest")


def is_exact_int_equatable(link):
    # ELEMENT_TYPE_I4 and VALUETYPE TypeDef(System.Int32) are the same
    # primitive at the signature level. No external or TypeRef aliases.
    return table_name(link)=="TypeSpec" and blob(link.row.Signature).hex() in (
        "1512380108","151238011118")


def verify_equatable(tables):
    scalar=at(tables,"TypeDef",INT32)
    eq=at(tables,"TypeDef",EQUATABLE)
    ifaces=[r for r in rows(tables,"InterfaceImpl")
            if r.Class.row is scalar and is_exact_int_equatable(r.Interface)]
    need(type_name(scalar)=="System.Int32" and type_name(eq)=="System.IEquatable`1"
         and table_name(scalar.Extends)=="TypeDef" and type_name(scalar.Extends.row)=="System.ValueType"
         and len(ifaces)==1,"puzzle_remove_wrong_int32_interface")
    live=[f.row for f in scalar.FieldList if not f.row.Flags.fdStatic]
    need(len(live)==1 and str(live[0].Name)=="m_value" and blob(live[0].Signature).hex()=="0608"
         and not live[0].Flags.fdHasFieldRVA,"puzzle_remove_wrong_int32_payload")
    terminal=exact_method(tables,INT32,0x58,"Equals","20010208")
    slot=exact_method(tables,EQUATABLE,0x8c,"Equals","2001021300")
    need(slot.Flags.mdAbstract and slot.Flags.mdVirtual and not slot.Flags.mdStatic
         and terminal.Flags.mdPublic and terminal.Flags.mdVirtual and terminal.Flags.mdFinal
         and not terminal.Flags.mdStatic,
         "puzzle_remove_wrong_int32_equals_flags")
    for edge in rows(tables,"MethodImpl"):
        if edge.Class.row is not scalar:
            continue
        dec=edge.MethodDeclaration
        need(not (dec.row is slot or (table_name(dec)=="MemberRef" and
                 str(dec.row.Name)=="Equals" and is_exact_int_equatable(dec.row.Class))),
             "puzzle_remove_int32_equals_explicit_override")


def internal_method(t,owner,rid,name,sig,static):
    leaf=exact_method(t,owner,rid,name,sig)
    need(not leaf.Rva and bool(leaf.ImplFlags.miInternalCall)
         and bool(leaf.Flags.mdStatic)==static and not leaf.Flags.mdPinvokeImpl,
         "puzzle_remove_wrong_internal_array_binding")


def verify_copy(mono, methods):
    """The original Copy has EH, pinned but not executed by this valid subset."""
    t=mono.net.mdtables
    sig="0005011280a4081280a40808"
    raw=exact_method(t,ARRAY,0x436,"Copy",sig)
    got=CilMethodBody(_DnfileMethodBodyReader(mono,raw))
    need(raw.Flags.mdStatic and not raw.Flags.mdPinvokeImpl and raw.Rva and
         got.local_var_sig_tok is not None and got.local_var_sig_tok.table==0x11 and
         blob(at(t,"StandAloneSig",got.local_var_sig_tok.rid).Signature).hex()=="070908080e1280cc1280cc081c081c",
         "puzzle_remove_wrong_array_copy_layout")
    spans=[(h.try_start,h.try_end,h.handler_start,h.handler_end) for h in got.exception_handlers]
    need(spans==COPY_HANDLERS and all(h.exception_type==0 for h in got.exception_handlers),
         "puzzle_remove_wrong_array_copy_eh")
    r=methods[0x06000436]
    decoded=r.get("instructions") or []
    need(r.get("assembly")==CLR and r.get("rva")==int(raw.Rva) and r.get("name")=="Copy"
         and r.get("signature_hex")==sig and r.get("declaring_type_token")=="0x02000029"
         and r.get("body_status")=="decoded"
         and r.get("local_signature_hex")=="070908080e1280cc1280cc081c081c"
         and r.get("exception_handlers")==[dict(handler_type="0",try_start=a,try_end=b,
             handler_start=c,handler_end=d) for a,b,c,d in COPY_HANDLERS]
         and len(got.instructions)==len(decoded)
         and all(i.offset==d.get("offset") and i.opcode.name==d.get("opcode")
                 and i.get_bytes().hex()==d.get("bytes") for i,d in zip(got.instructions,decoded)),
         "puzzle_remove_array_copy_audit_mismatch")
    bytes_match(0x436,(i.get_bytes() for i in got.instructions))


def prove_puzzle_native_remove(mono, methods):
    """Authenticate the Remove, equality, and primitive array success path."""
    t=mono.net.mdtables
    assemblies=rows(t,"Assembly")
    need(len(assemblies)==1 and str(assemblies[0].Name)=="mscorlib" and
         identity(assemblies[0])[-1].hex()=="b77a5c561934e089",
         "puzzle_remove_wrong_signed_mono")
    # Common default-Comparer and generic Array.IndexOf source. The narrower
    # typed branch below proves why Int32 selects GenericEqualityComparer.
    verify_mono(mono,methods)
    verify_equatable(t)
    comparator=at(t,"TypeDef",GENERIC_COMPARER)
    need(type_name(comparator)=="System.Collections.Generic.GenericEqualityComparer`1" and
         not any(edge.Class.row is comparator for edge in rows(t,"MethodImpl")),
         "puzzle_remove_wrong_generic_comparer_type")
    check_generic_local(comparator.Extends,COMPARER,b"\x01\x13\x00")
    typed=exact_method(t,GENERIC_COMPARER,0xcf3,"Equals","20020213001300")
    need(typed.Flags.mdVirtual and not typed.Flags.mdNewSlot and not typed.Flags.mdStatic,
         "puzzle_remove_wrong_generic_equals_slot")
    mono_member(t,0xeb,EQUATABLE,"Equals","2001021300",b"\x01\x13\x00")
    need(blob(at(t,"TypeSpec",0x89).Signature).hex()=="1300",
         "puzzle_remove_wrong_constrained_type")
    spec=at(t,"MethodSpec",0x35)
    index=exact_method(t,ARRAY,0x479,"IndexOf","100104081d1e001e000808")
    need(blob(spec.Instantiation).hex()=="0a011300" and
         resolves_local_method(spec.Method,at(t,"TypeDef",ARRAY),index),
         "puzzle_remove_wrong_indexof_bind")
    for rid,name,sig in ((0xfe,"IndexOf","2001081300"),(0x127,"RemoveAt","20010108"),
                         (0x120,"Shift","2002010808"),(0x103,"_version","0608")):
        mono_member(t,rid,LIST,name,sig,b"\x01\x13\x00")
    for owner,rid,name,sig,ops,edges,branches in (
        (LIST,0xd4c,"Remove","2001021300","ldarg.0 ldarg.1 callvirt stloc.0 ldloc.0 ldc.i4.m1 beq "
            "ldarg.0 ldloc.0 callvirt ldloc.0 ldc.i4.m1 ceq ldc.i4.0 ceq ret",
            {2:0x0a0000fe,9:0x0a000127},{6:10}),
        (LIST,0xd3f,"IndexOf","2001081300","ldarg.0 ldfld ldarg.1 ldc.i4.0 ldarg.0 ldfld call ret",
            {1:0x0a0000f2,5:0x0a0000f7,6:0x2b000035},{}),
        (LIST,0xd4e,"RemoveAt","20010108","ldarg.1 ldc.i4.0 blt ldarg.1 ldarg.0 ldfld blt.un ldstr "
            "newobj throw ldarg.0 ldarg.1 ldc.i4.m1 call ldarg.0 ldfld ldarg.0 ldfld ldc.i4.1 call "
            "ldarg.0 dup ldfld ldc.i4.1 add stfld ret",
            {5:0x0a0000f7,8:0x06003b1c,13:0x0a000120,15:0x0a0000f2,17:0x0a0000f7,19:0x06000432,
             22:0x0a000103,25:0x0a000103},{2:7,6:10}),
        (GENERIC_COMPARER,0xcf3,"Equals","20020213001300","ldarg.1 box brtrue ldarg.2 box ldnull ceq ret "
            "ldarga.s ldarg.2 constrained. callvirt ret",
            {1:0x1b000089,4:0x1b000089,10:0x1b000089,11:0x0a0000eb},{2:8}),
        (INT32,0x58,"Equals","20010208","ldarg.1 ldarg.0 ldind.i4 ceq ret",{},{}),
    ):
        exact_body(mono,methods,owner,rid,name,sig,ops,edges,branches)
    for owner,rid,name,sig in ((LIST,0xd42,"Shift","2002010808"),(ARRAY,0x432,"Clear","0003011280a40808"),
                               (COMPARER,0xce8,".cctor","000001"),(0x33,0x513,"IsAssignableFrom","2001021280cc")):
        code,_=exact_body(mono,methods,owner,rid,name,sig)
        bytes_match(rid,(i.get_bytes() for i in code))
    verify_copy(mono,methods)
    for rid,name,sig,static in ((0x433,"ClearInternal","0003011280a40808",True),
                                (0x410,"FastCopy","0005021280a4081280a40808",True),
                                (0x409,"GetLength","20010808",False),(0x40b,"GetLowerBound","20010808",False),
                                (0x40e,"GetValueImpl","20011c08",False),(0x40f,"SetValueImpl","2002011c08",False)):
        internal_method(t,ARRAY,rid,name,sig,static)
    return {"closed_spec":CLOSED,"remove_method":0x06000d4c,"first_match":True,
            "clears_tail":True,"managed_exception_dispatch":False}
