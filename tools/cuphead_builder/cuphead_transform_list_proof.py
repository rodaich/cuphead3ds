"""Source-only proof for the exact Mono comparer used by original List<Transform> sites."""
import argparse
from pathlib import Path

try:
    from . import cuphead_arm11_aot as aot
    from .cuphead_collision_layout import Metadata, blob, identity, rows, table_name, type_name
    from .cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
except ImportError:
    import cuphead_arm11_aot as aot
    from cuphead_collision_layout import Metadata, blob, identity, rows, table_name, type_name
    from cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader

GAME, CORE, CLR = "Assembly-CSharp.dll","UnityEngine.CoreModule.dll","mscorlib.dll"
LIST, ARRAY, COMPARER, DEFAULT = 0x10e,0x29,0x106,0x107
TRANSFORM, RECT, COMPONENT, OBJECT = 0xe9,0xed,0x28,0xc3
LIST_SIGNATURE = "15120501120d"


class TransformListProofError(ValueError):
    pass


def need(ok, message):
    if not ok:
        raise TransformListProofError(message)


def at(tables, table, rid):
    entries=rows(tables,table)
    need(1<=rid<=len(entries), "transform_list_missing_metadata_row")
    return entries[rid-1]


def exact_method(tables, owner, rid, name, signature):
    cls=at(tables,"TypeDef",owner)
    raw=at(tables,"MethodDef",rid)
    need(str(raw.Name)==name and blob(raw.Signature).hex()==signature
         and any(entry.row is raw for entry in cls.MethodList), "transform_list_wrong_original_method")
    return raw


def exact_body(pe, methods, owner, rid, name, signature, ops=None, edges=None, branches=None):
    tables=pe.net.mdtables
    method=exact_method(tables,owner,rid,name,signature)
    row=methods[0x06000000|rid]
    native=CilMethodBody(_DnfileMethodBodyReader(pe,method))
    slot=native.local_var_sig_tok
    locals_hex=blob(at(tables,"StandAloneSig",slot.rid).Signature).hex() if slot is not None and slot.table==0x11 else ""
    code=native.instructions
    decoded=row.get("instructions") or []
    need(row.get("declaring_type_token")==f"0x{0x02000000|owner:08x}" and row.get("name")==name
         and row.get("signature_hex")==signature and row.get("rva")==int(method.Rva)
         and row.get("body_status")=="decoded" and row.get("exception_handlers")==[]
         and (row.get("local_signature_hex") or "")==locals_hex and not native.exception_handlers
         and len(code)==len(decoded) and all(int(i.offset)==a.get("offset") and i.opcode.name==a.get("opcode")
                                            and i.get_bytes().hex()==a.get("bytes") for i,a in zip(code,decoded)),
         "transform_list_original_body_disagrees_with_audit")
    check_opcodes(code,ops,edges,branches)
    return code, decoded


def check_opcodes(code, ops=None, edges=None, branches=None):
    if ops:
        need(" ".join(i.opcode.name for i in code)==ops,"transform_list_original_opcode_shape_changed")
    for index, token in (edges or {}).items():
        need(getattr(code[index].operand,"value",None)==token,"transform_list_wrong_original_operand")
    for index, target in (branches or {}).items():
        need(code[index].operand==code[target].offset,"transform_list_wrong_original_branch")


def same_assembly(ref, target, name):
    return (table_name(ref)=="AssemblyRef" and ref.row is not None and str(ref.row.Name)==name
            and identity(ref.row)==identity(target))


def generic_owner(blob_hex, expected_sig):
    need(blob_hex==expected_sig,"transform_list_wrong_closed_generic_signature")


def no_equality_interface(core, clr):
    """Close the exact inheritance graph; reject unknown interfaces rather than infer."""
    core_names={TRANSFORM:"UnityEngine.Transform", RECT:"UnityEngine.RectTransform",
                COMPONENT:"UnityEngine.Component", OBJECT:"UnityEngine.Object"}
    classes={key:at(core,"TypeDef",key) for key in core_names}
    clr_asm=at(clr,"Assembly",1)
    for rid,name in core_names.items():
        row=classes[rid]
        need(type_name(row)==name,"transform_list_wrong_transform_hierarchy")
        expected={RECT:TRANSFORM,TRANSFORM:COMPONENT,COMPONENT:OBJECT}.get(rid)
        base=row.Extends
        if expected:
            need(table_name(base)=="TypeDef" and base.row is classes[expected],
                 "transform_list_wrong_transform_base")
        else:
            need(table_name(base)=="TypeRef" and type_name(base.row)=="System.Object"
                 and same_assembly(base.row.ResolutionScope,clr_asm,"mscorlib"),
                 "transform_list_wrong_system_object_base")
        if rid!=OBJECT:
            need(not any(str(m.row.Name)=="Equals" and blob(m.row.Signature).hex()=="2001021c"
                         for m in row.MethodList),"transform_list_unverified_equals_override")
    need(not any(any(entry.Class.row is c for c in classes.values()) for entry in rows(core,"MethodImpl")),
         "transform_list_unverified_explicit_dispatch")
    clr_iter=[i for i in rows(clr,"TypeDef") if type_name(i)=="System.Collections.IEnumerable"]
    need(len(clr_iter)==1 and not any(i.Class.row is clr_iter[0] for i in rows(clr,"InterfaceImpl")),
         "transform_list_unknown_enumeration_interface")
    for impl in rows(core,"InterfaceImpl"):
        if not any(impl.Class.row is c for c in classes.values()):
            continue
        ref=impl.Interface
        need(impl.Class.row is classes[TRANSFORM] and table_name(ref)=="TypeRef"
             and type_name(ref.row)=="System.Collections.IEnumerable"
             and same_assembly(ref.row.ResolutionScope,clr_asm,"mscorlib"),
             "transform_list_unverified_transform_interface")


def prove_transform_list(original, canonical_audit_dir):
    log=Path(canonical_audit_dir)/"CUPHEAD-MANAGED-METHODS.jsonl"
    need(log.is_file(),"transform_list_requires_fresh_canonical_audit")
    game, core, mono=(aot.read_methods(log,n) for n in (GAME,CORE,CLR))
    md=Metadata(Path(original))
    try:
        cp=md.load(md.directory/CORE); mp=md.load(md.directory/CLR)
        gt,ct,mt=(p.net.mdtables for p in (md.game,cp,mp))
        need(str(at(gt,"Assembly",1).Name)=="Assembly-CSharp"
             and str(at(ct,"Assembly",1).Name)=="UnityEngine.CoreModule"
             and identity(at(mt,"Assembly",1))[-1].hex()=="b77a5c561934e089",
             "transform_list_wrong_assemblies")
        no_equality_interface(ct,mt)
        for rid,owner,name in ((0x1985,0x43c,"<players>k__BackingField"),(0x453d,0xa2c,"ignoredPlatforms")):
            row=at(gt,"Field",rid)
            need(str(row.Name)==name and not row.Flags.fdStatic and blob(row.Signature).hex()=="06"+LIST_SIGNATURE
                 and any(e.row is row for e in at(gt,"TypeDef",owner).FieldList),"transform_list_wrong_backing_field")
        # The TypeSpec element and generic class must bind to exact original AssemblyRefs.
        for rid,name,scope,tables,defrid in ((1,"System.Collections.Generic.List`1","mscorlib",mt,LIST),
                                           (3,"UnityEngine.Transform","UnityEngine.CoreModule",ct,TRANSFORM)):
            ref=at(gt,"TypeRef",rid)
            need(type_name(ref)==name==type_name(at(tables,"TypeDef",defrid))
                 and same_assembly(ref.ResolutionScope,at(tables,"Assembly",1),scope),"transform_list_wrong_type_scope")
        for rid,name,sig in ((0x6fa,"Contains","2001021300"),(0x49e,"Add","2001011300")):
            member=at(gt,"MemberRef",rid)
            need(str(member.Name)==name and blob(member.Signature).hex()==sig
                 and table_name(member.Class)=="TypeSpec","transform_list_wrong_list_member")
            generic_owner(blob(member.Class.row.Signature).hex(),LIST_SIGNATURE)
        def g(owner,rid,name,sig,ops=None,edges=None):
            return exact_body(md.game,game,owner,rid,name,sig,ops,edges)
        g(0x43c,0xfee,"get_players","2000"+LIST_SIGNATURE,"ldarg.0 ldfld ret",{1:0x04001985})
        raw_add,add=g(0x43c,0xff2,"AddChild","200101120d",edges={1:0x06000fee,3:0x0a0006fa,6:0x06000fee,8:0x0a00049e})
        need(" ".join(i.opcode.name for i in raw_add[:9])==
             "ldarg.0 call ldarg.1 callvirt brtrue ldarg.0 call ldarg.1 callvirt"
             and raw_add[4].operand==raw_add[9].offset,"transform_list_wrong_AddChild_branch")
        _,ignored=g(0xa2c,0x3e03,"IsPlatformIgnored","200102120d","ldarg.0 ldfld ldarg.1 callvirt ret",
                    {1:0x0400453d,3:0x0a0006fa})
        for operand,name,sig,rid in ((add[3]["operand"],"Contains","2001021300",0x6fa),
                                    (add[8]["operand"],"Add","2001011300",0x49e),
                                    (ignored[3]["operand"],"Contains","2001021300",0x6fa)):
            need(operand.get("table")=="MemberRef" and operand.get("rid")==rid and operand.get("signature_hex")==sig
                 and operand.get("declaring_symbol")=="System.Collections.Generic.List`1::"+name
                 and operand.get("scope_assembly")=="mscorlib" and operand.get("scope_public_key_token")=="b77a5c561934e089"
                 and operand.get("owner_type_spec_hex")==LIST_SIGNATURE,"transform_list_wrong_canonical_scope")
        verify_mono(mp,mono)
        verify_unity(cp,core,mt)
        return {"original_transform_list_comparer_verified":True,"list_growth_bound":False,
                "contains_offsets":{0x06000ff2:int(add[3]["offset"]),0x06003e03:int(ignored[3]["offset"])}}
    finally:
        md.close()


def check_generic_local(ref, owner, rest):
    need(table_name(ref)=="TypeSpec","transform_list_wrong_local_generic_owner")
    sig=blob(ref.row.Signature)
    need(sig[:2]==b"\x15\x12","transform_list_wrong_local_generic_kind")
    coded,end=aot.compressed_uint(sig,2)
    need(coded==owner<<2 and sig[end:]==rest,"transform_list_wrong_local_generic_signature")


def mono_member(tables,rid,owner,name,sig,rest):
    member=at(tables,"MemberRef",rid)
    need(str(member.Name)==name and blob(member.Signature).hex()==sig,
         "transform_list_wrong_Mono_member")
    check_generic_local(member.Class,owner,rest)
    return member


MONO_DEFAULT_OPS = "ldarg.1 box brtrue ldarg.2 box ldnull ceq ret ldarga.s ldarg.2 box constrained. callvirt ret"
MONO_CONTAINS_OPS = "ldarg.0 ldfld ldarg.1 ldc.i4.0 ldarg.0 ldfld call ldc.i4.m1 ceq ldc.i4.0 ceq ret"
MONO_CCTOR_OPS = ("ldtoken call ldtoken call callvirt brfalse ldtoken call ldc.i4.1 newarr dup ldc.i4.0 "
                  "ldtoken call stelem.ref callvirt call castclass stsfld br newobj stsfld ret")
MONO_INDEX_OPS = ("ldarg.0 brtrue ldstr newobj throw ldarg.3 ldc.i4.0 blt ldarg.2 ldarg.0 ldc.i4.0 callvirt blt "
                  "ldarg.2 ldc.i4.1 sub ldarg.0 ldc.i4.0 callvirt ldarg.3 sub ble newobj throw ldarg.2 ldarg.3 "
                  "add stloc.0 call stloc.1 ldarg.2 stloc.2 br ldloc.1 ldarg.0 ldloc.2 ldelem ldarg.1 callvirt "
                  "brfalse ldloc.2 ret ldloc.2 ldc.i4.1 add stloc.2 ldloc.2 ldloc.0 blt ldc.i4.m1 ret")
UNITY_EQUALS_OPS = ("nop ldarg.1 isinst stloc.0 ldloc.0 ldnull call brfalse ldarg.1 brfalse ldarg.1 isinst "
                    "brtrue ldc.i4.0 stloc.1 br ldarg.0 ldloc.0 call stloc.1 br ldloc.1 ret")
UNITY_COMPARE_OPS = ("nop ldarg.0 ldnull ceq stloc.0 ldarg.1 ldnull ceq stloc.1 ldloc.1 brfalse ldloc.0 brfalse "
                     "ldc.i4.1 stloc.2 br ldloc.1 brfalse ldarg.0 call ldc.i4.0 ceq stloc.2 br ldloc.0 brfalse "
                     "ldarg.1 call ldc.i4.0 ceq stloc.2 br ldarg.0 ldarg.1 call stloc.2 br ldloc.2 ret")


def resolves_local_method(link, owner, expected):
    """A same-module MemberRef may name the exact generic MethodDef."""
    if table_name(link)=="MethodDef":
        return link.row is expected
    if table_name(link)!="MemberRef" or link.row is None:
        return False
    member=link.row
    if (table_name(member.Class)!="TypeDef" or member.Class.row is not owner
            or str(member.Name)!=str(expected.Name)
            or blob(member.Signature)!=blob(expected.Signature)):
        return False
    matches=[edge.row for edge in owner.MethodList
             if str(edge.row.Name)==str(expected.Name)
             and blob(edge.row.Signature)==blob(expected.Signature)]
    return len(matches)==1 and matches[0] is expected


def verify_mono(pe, methods):
    t=pe.net.mdtables
    def m(owner,rid,name,sig,ops=None,edges=None,branches=None):
        return exact_body(pe,methods,owner,rid,name,sig,ops,edges,branches)
    exact_method(t,LIST,0xd1d,"Add","2001011300")
    m(LIST,0xd28,"Contains","2001021300",MONO_CONTAINS_OPS,
      {1:0x0a0000f2,5:0x0a0000f7,6:0x2b000034})
    mono_member(t,0xf2,LIST,"_items","061d1300",b"\x01\x13\x00")
    mono_member(t,0xf7,LIST,"_size","0608",b"\x01\x13\x00")
    spec=at(t,"MethodSpec",0x34)
    index=exact_method(t,ARRAY,0x479,"IndexOf","100104081d1e001e000808")
    need(blob(spec.Instantiation)==b"\x0a\x01\x13\x00","transform_list_wrong_Mono_IndexOf_generic_argument")
    need(resolves_local_method(spec.Method,at(t,"TypeDef",ARRAY),index),
         "transform_list_wrong_Mono_IndexOf_local_target")
    m(ARRAY,0x479,"IndexOf","100104081d1e001e000808",MONO_INDEX_OPS,
      {28:0x0a000031,36:0x1b00002f,38:0x0a000032},{32:46,39:42,48:33})
    need(blob(at(t,"TypeSpec",0x2f).Signature)==b"\x1e\x00","transform_list_wrong_Mono_method_type")
    mono_member(t,49,COMPARER,"get_Default","000015128418011300",b"\x01\x1e\x00")
    mono_member(t,50,COMPARER,"Equals","20020213001300",b"\x01\x1e\x00")
    exact_method(t,COMPARER,0xcec,"Equals","20020213001300")
    m(COMPARER,0xced,"get_Default","000015128418011300","ldsfld ret",{0:0x0a0000e5})
    m(COMPARER,0xce8,".cctor","000001",MONO_CCTOR_OPS,
      {0:0x1b000084,2:0x1b000085,4:0x06000513,20:0x0a0000e6,21:0x0a0000e5},{5:20,19:22})
    need(type_name(at(t,"TypeDef",0xe))=="System.IEquatable`1"
         and blob(at(t,"TypeSpec",0x84).Signature).hex()=="151238011300"
         and blob(at(t,"TypeSpec",0x85).Signature).hex()=="1300",
         "transform_list_wrong_Mono_comparer_condition")
    mono_member(t,229,COMPARER,"_default","0615128418011300",b"\x01\x13\x00")
    mono_member(t,230,DEFAULT,".ctor","200001",b"\x01\x13\x00")
    exact_method(t,DEFAULT,0xcee,".ctor","200001")
    need(any(n.NestedClass.row is at(t,"TypeDef",DEFAULT) and n.EnclosingClass.row is at(t,"TypeDef",COMPARER)
             for n in rows(t,"NestedClass")),"transform_list_wrong_Mono_default_comparer_type")
    check_generic_local(at(t,"TypeDef",DEFAULT).Extends,COMPARER,b"\x01\x13\x00")
    m(DEFAULT,0xcf0,"Equals","20020213001300",MONO_DEFAULT_OPS,
      {1:0x1b000085,4:0x1b000085,10:0x1b000085,11:0x1b000085,12:0x06000002},{2:8})
    need(exact_method(t,2,2,"Equals","2001021c").Flags.mdVirtual,
         "transform_list_wrong_Mono_Object_Equals")


def verify_unity(pe, methods, clr):
    t=pe.net.mdtables
    def u(rid,name,sig,ops=None,edges=None,branches=None):
        return exact_body(pe,methods,OBJECT,rid,name,sig,ops,edges,branches)
    need(exact_method(t,OBJECT,0xf9d,"Equals","2001021c").Flags.mdVirtual,
         "transform_list_wrong_Unity_Equals_dispatch")
    u(0xf9d,"Equals","2001021c",UNITY_EQUALS_OPS,{2:0x020000c3,6:0x06000fb0,11:0x020000c3,18:0x06000f9f},
      {7:16,9:16,12:16,15:21,20:21})
    u(0xfb0,"op_Equality","00020212830c12830c","nop ldarg.0 ldarg.1 call stloc.0 br ldloc.0 ret",
      {3:0x06000f9f},{5:6})
    u(0xf9f,"CompareBaseObjects","00020212830c12830c",UNITY_COMPARE_OPS,
      {19:0x06000fa0,27:0x06000fa0,34:0x0a000095},{10:16,12:16,15:37,17:24,23:37,25:32,31:37,36:37})
    u(0xfa0,"IsNativeObjectAlive","00010212830c","nop ldarg.0 callvirt ldsfld call stloc.0 br ldloc.0 ret",
      {2:0x06000fa1,3:0x0a000002,4:0x0a000045},{6:7})
    u(0xfa1,"GetCachedPtr","200018","nop ldarg.0 ldfld stloc.0 br ldloc.0 ret",{2:0x040001de},{4:5})
    raw=at(t,"Field",0x1de)
    need(str(raw.Name)=="m_CachedPtr" and blob(raw.Signature).hex()=="0618" and not raw.Flags.fdStatic
         and any(e.row is raw for e in at(t,"TypeDef",OBJECT).FieldList),"transform_list_wrong_Unity_cached_pointer")
    for rid,owner,name,sig in ((149,"System.Object","ReferenceEquals","0002021c1c"),
                              (2,"System.IntPtr","Zero","0618"),(69,"System.IntPtr","op_Inequality","0002021818")):
        member=at(t,"MemberRef",rid)
        need(str(member.Name)==name and blob(member.Signature).hex()==sig and table_name(member.Class)=="TypeRef"
             and type_name(member.Class.row)==owner
             and same_assembly(member.Class.row.ResolutionScope,at(clr,"Assembly",1),"mscorlib"),
             "transform_list_wrong_Unity_CLR_operand")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("canonical_audit",type=Path)
    parser.add_argument("original_game_dll",type=Path)
    args=parser.parse_args()
    try:
        prove_transform_list(args.original_game_dll,args.canonical_audit)
    except TransformListProofError as exc:
        print(str(exc))
        return 2
    except Exception:
        print("transform_list_source_proof_preparation_failed")
        return 2
    print("PASS: original scoped Transform list and Mono comparer with exact Unity wrapper equality")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
