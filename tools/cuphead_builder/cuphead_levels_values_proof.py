"""Private original Levels enum proof. Never print or persist extracted values."""
from dataclasses import dataclass, field

try:
    from .cuphead_collision_layout import blob, identity, rows, table_name, type_name
    from .cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
    from .cuphead_playerdata_layout import signed_mscorlib
    from .cuphead_transform_list_proof import CLR, at, check_opcodes, exact_body, exact_method, same_assembly
except ImportError:
    from cuphead_collision_layout import blob, identity, rows, table_name, type_name
    from cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
    from cuphead_playerdata_layout import signed_mscorlib
    from cuphead_transform_list_proof import CLR, at, check_opcodes, exact_body, exact_method, same_assembly


class LevelsProofError(ValueError):
    pass


LEVELS = 0x020002ee
VALUE_FIELD = 0x040010ec
WRAPPER_SPEC = 0x2b00007e
TYPE_INFO = 0x06003e17
VALUES_FIELD = 0x040018d4
INT_CMP_FIELD = 0x040018dc
LEVEL_COUNT = 70


@dataclass(frozen=True)
class LevelsProof:
    # Equal aliases remain separate elements. Never expose these tuples in a report.
    table_order_words: tuple[int, ...] = field(repr=False)
    unsigned_order_words: tuple[int, ...] = field(repr=False)
    aliased_elements: int
    raw_runtime_boundary_verified: bool = False


def need(condition, why):
    if not condition:
        raise LevelsProofError(why)


def read_i4_constants(tables, owner):
    """Read width-checked CLI Constant rows; do not use declaration order as sort order."""
    values=[]
    names=set()
    by_parent={}
    for row in rows(tables,"Constant"):
        if table_name(row.Parent)=="Field":
            by_parent.setdefault(id(row.Parent.row),[]).append(row)
    for rid,entry in enumerate(owner.FieldList,VALUE_FIELD&0xffffff):
        f=at(tables,"Field",rid)
        name=str(f.Name)
        need(entry.row is f and name not in names,"levels_field_order")
        names.add(name)
        constants=by_parent.get(id(f),[])
        if rid==VALUE_FIELD&0xffffff:
            need(name=="value__" and blob(f.Signature).hex()=="0608" and not f.Flags.fdStatic
                 and not f.Flags.fdLiteral and f.Flags.fdSpecialName and f.Flags.fdRTSpecialName
                 and not constants and not f.Flags.fdHasFieldRVA,"levels_wrong_i4_storage")
        else:
            need(blob(f.Signature).hex()=="06118bb8" and f.Flags.fdStatic and f.Flags.fdLiteral
                 and f.Flags.fdHasDefault and not f.Flags.fdHasFieldRVA,
                 "levels_wrong_literal_field")
            need(len(constants)==1 and constants[0].Type==8 and constants[0].Padding==0,
                 "levels_wrong_i4_constant")
            raw=blob(constants[0].Value)
            need(len(raw)==4,"levels_wrong_i4_width")
            values.append(int.from_bytes(raw,"little"))
    need(len(values)==LEVEL_COUNT,"levels_wrong_literal_count")
    return LevelsProof(tuple(values),tuple(sorted(values)),len(values)-len(set(values)))


def exact_body_with_eh(pe, audit, owner, rid, name, sig):
    """Match the raw CLR method including EH; never treat finally as plain IL flow."""
    tables=pe.net.mdtables
    m=exact_method(tables,owner,rid,name,sig)
    body=CilMethodBody(_DnfileMethodBodyReader(pe,m))
    rec=audit[0x06000000|rid]
    eh_keys=("try_start","try_end","handler_start","handler_end")
    handlers=[{"handler_type":str(h.exception_type),**{k:getattr(h,k) for k in eh_keys}}
              for h in body.exception_handlers]
    slot=body.local_var_sig_tok
    loc=blob(at(tables,"StandAloneSig",slot.rid).Signature).hex() if slot is not None and slot.table==0x11 else ""
    code=body.instructions
    need(rec.get("declaring_type_token")==f"0x{0x02000000|owner:08x}" and rec.get("name")==name
         and rec.get("signature_hex")==sig and rec.get("body_status")=="decoded" and rec.get("rva")==int(m.Rva)
         and handlers==rec.get("exception_handlers") and handlers and all(h["handler_type"]=="2" for h in handlers)
         and loc==(rec.get("local_signature_hex") or "") and len(code)==len(rec.get("instructions",[]))
         and all(i.offset==r["offset"] and i.opcode.name==r["opcode"] and i.get_bytes().hex()==r["bytes"]
                 for i,r in zip(code,rec["instructions"])),"levels_raw_eh_body_disagrees")
    return code


def signed_member(tables, clr, rid, cls, name, sig):
    m=at(tables,"MemberRef",rid)
    need(table_name(m.Class)=="TypeRef" and type_name(m.Class.row)==cls and str(m.Name)==name
         and blob(m.Signature).hex()==sig and same_assembly(m.Class.row.ResolutionScope,clr,"mscorlib"),
         "levels_wrong_signed_member")


def check_mono_values(mono, audit):
    t=mono.net.mdtables
    for rid,name in ((0x28,"System.Enum"),(0x29,"System.Array"),(6,"System.Int32"),(0x661,"System.MonoEnumInfo")):
        need(type_name(at(t,"TypeDef",rid))==name,"levels_wrong_clr_type")
    native=exact_method(t,0x661,TYPE_INFO&0xffffff,"get_enum_info","0002011280cc10119984")
    need(not native.Rva and native.Flags.mdStatic and native.ImplFlags.miInternalCall,
         "levels_wrong_native_enum_boundary")
    exact_body(mono,audit,0x28,0x3cb,"GetValues","00011280a41280cc",
               "ldarg.0 brtrue ldstr newobj throw ldarg.0 callvirt brtrue ldstr ldstr newobj throw ldarg.0 "
               "ldloca.s call ldloca.s ldfld callvirt castclass ret",
               {3:0x06003b17,6:0x060004d8,10:0x06003b10,14:0x06003e19,16:VALUES_FIELD,
                17:0x06000434,18:0x02000029},{1:5,7:12})
    init,_=exact_body(mono,audit,0x661,0x3e16,".cctor","000001")
    check_opcodes(init[4:6],"newobj stsfld",{0:0x06003e20,1:INT_CMP_FIELD})
    cmp=at(t,"TypeDef",0x664)
    need(type_name(cmp)=="IntComparer","levels_wrong_comparer_type")
    exact_method(t,0x664,0x3e20,".ctor","200001")
    exact_body(mono,audit,0x664,0x3e21,"Compare","2002081c1c",
               "ldarg.1 unbox.any stloc.0 ldarg.2 unbox.any stloc.1 ldloc.0 ldloc.1 bne.un ldc.i4.0 ret "
               "ldloc.0 ldloc.1 bge.un ldc.i4.m1 ret ldc.i4.1 ret",
               {1:0x02000006,4:0x02000006},{8:11,13:16})
    exact_body(mono,audit,0x664,0x3e22,"Compare","2002080808",
               "ldarg.1 ldarg.2 bne.un ldc.i4.0 ret ldarg.1 ldarg.2 bge.un ldc.i4.m1 ret ldc.i4.1 ret",
               {},{2:5,7:10})
    for rid,hex_ in zip(range(6,14),("1d05","1d07","1d09","1d0b","1d08","1d06","1d04","1d0a")):
        need(blob(at(t,"TypeSpec",rid).Signature).hex()==hex_,"levels_wrong_array_type_test")
    info=exact_body_with_eh(mono,audit,0x661,0x3e19,"GetInfo","0002011280cc10119984")
    for i,spec in enumerate(range(6,10)):
        pos=41+4*i
        check_opcodes(info[pos:pos+4],"ldarg.1 ldfld isinst brtrue",{1:VALUES_FIELD,2:0x1b000000|spec})
        need(info[pos+3].operand==info[84].offset,"levels_wrong_unsigned_array_branch")
    check_opcodes(info[57:64],"ldarg.1 ldfld isinst brfalse ldsfld stloc.2 br",
                  {1:VALUES_FIELD,2:0x1b00000a,4:INT_CMP_FIELD})
    need(info[60].operand==info[64].offset and info[63].operand==info[84].offset,"levels_wrong_i4_branch")
    check_opcodes(info[36:41],"ldarg.0 ldarg.1 call ldnull stloc.2",{2:TYPE_INFO})
    check_opcodes(info[84:90],"ldarg.1 ldfld ldarg.1 ldfld ldloc.2 call",
                  {1:VALUES_FIELD,3:0x040018d5,5:0x06000448})


def prove_original_levels(md, game, mono_audit):
    t=md.game.net.mdtables
    enum=at(t,"TypeDef",LEVELS&0xffffff)
    need(str(at(t,"Assembly",1).Name)=="Assembly-CSharp" and type_name(enum)=="Levels"
         and table_name(enum.Extends)=="TypeRef","levels_wrong_game_enum_scope")
    _, mt=signed_mscorlib(md,enum.Extends.row,"System.Enum")
    mono=md.load(md.directory/CLR)
    need(mono.net.mdtables is mt,"levels_wrong_linked_mono")
    clr=at(mt,"Assembly",1)
    need(identity(clr)[-1].hex()=="b77a5c561934e089","levels_wrong_signed_assembly")
    for rid,cls,name,sig in ((0x366,"System.Type","GetTypeFromHandle","0001126d1182ad"),
                             (0x4f3,"System.Type","get_IsEnum","200002"),
                             (0x4f4,"System.ArgumentException",".ctor","2001010e"),
                             (0x4f5,"System.Enum","GetValues","0001128235126d")):
        signed_member(t,clr,rid,cls,name,sig)
    need(type_name(at(t,"TypeDef",0x391))=="EnumUtils","levels_wrong_enumutils_owner")
    m=exact_method(t,0x391,0xaff,"GetValues","1001001d1e00")
    spec=at(t,"MethodSpec",WRAPPER_SPEC&0xffffff)
    need(m.Flags.mdStatic and table_name(spec.Method)=="MethodDef" and spec.Method.row is m
         and blob(spec.Instantiation).hex()=="0a01118bb8"
         and [g.Number for g in rows(t,"GenericParam") if g.Owner.row is m]==[0],
         "levels_wrong_closed_wrapper")
    for rid,hex_ in ((390,"1e00"),(391,"1d1e00")):
        need(blob(at(t,"TypeSpec",rid).Signature).hex()==hex_,"levels_wrong_wrapper_array")
    exact_body(md.game,game,0x391,0xaff,"GetValues","1001001d1e00",
               "ldtoken call callvirt brtrue ldstr newobj throw ldtoken call call castclass ret",
               {0:0x1b000186,1:0x0a000366,2:0x0a0004f3,5:0x0a0004f4,7:0x1b000186,
                8:0x0a000366,9:0x0a0004f5,10:0x1b000187},{3:7})
    data,_=exact_body(md.game,game,0x418,0xf10,".ctor","200001")
    check_opcodes(data[5:7],"call stloc.1",{0:WRAPPER_SPEC})
    coin=exact_body_with_eh(md.game,game,0x412,0xef7,".ctor","200001")
    check_opcodes(coin[11:16],"ldtoken call call callvirt stloc.1",
                  {0:LEVELS,1:0x0a000366,2:0x0a0004f5,3:0x0a00068e})
    check_mono_values(mono,mono_audit)
    return read_i4_constants(t,enum)
