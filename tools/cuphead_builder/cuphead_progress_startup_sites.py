"""Private proof of closed reference List sites in the original save managers.

This receipt proves metadata and IL, not a managed enumerator or finally runtime.
"""
try:
    from .cuphead_collision_layout import blob, identity, rows, table_name, type_name
    from .cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
    from .cuphead_level_progress_managers import prove_managers
    from .cuphead_levels_values_proof import exact_body_with_eh, signed_member
    from .cuphead_playerdata_list_proof import check_member, prove_mono_storage
    from .cuphead_playerinventory_layout import verify_resize_inner
    from .cuphead_transform_list_growth_probe import exact_growth_bodies
    from .cuphead_transform_list_proof import CLR, LIST, at, check_opcodes, exact_body, same_assembly
except ImportError:
    from cuphead_collision_layout import blob, identity, rows, table_name, type_name
    from cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
    from cuphead_level_progress_managers import prove_managers
    from cuphead_levels_values_proof import exact_body_with_eh, signed_member
    from cuphead_playerdata_list_proof import check_member, prove_mono_storage
    from cuphead_playerinventory_layout import verify_resize_inner
    from cuphead_transform_list_growth_probe import exact_growth_bodies
    from cuphead_transform_list_proof import CLR, LIST, at, check_opcodes, exact_body, same_assembly


class ProgressStartupError(ValueError):
    pass


def need(test, label):
    if not test:
        raise ProgressStartupError(label)


# Each tuple describes the original concrete newobj/callvirt and its typed field.
LIST_MEMBERS = (
    (0x68c, ".ctor", 0x04001809, "15120501129050"),
    (0x68d, ".ctor", 0x0400180b, "1512050112904c"),
    (0x68f, "Add",   0x0400180b, "1512050112904c"),
    (0x693, ".ctor", 0x04001822, "15120501129054"),
    (0x697, ".ctor", 0x04001824, "15120501129064"),
    (0x698, "Add",   0x04001824, "15120501129064"),
)
PARENT_SITES = (
    (0x9254d, 0x06000ef7, 0x040017e3, 0x02000412),
    (0x92558, 0x06000ef7, 0x040017e4, 0x02000412),
    (0x92563, 0x06000f0d, 0x040017eb, 0x02000417),
    (0x9256e, 0x06000f10, 0x040017ec, 0x02000418),
)


def verify_shapes(parent, coin, map_, level):
    for i, (site, method, field, _) in enumerate(PARENT_SITES):
        pos=12+3*i
        check_opcodes(parent[pos:pos+3], "ldarg.0 newobj stfld", {1:method, 2:field})
        need(parent[pos+1].offset==site,"progress_startup_parent_site_changed")
    check_opcodes(coin,
          "ldarg.0 newobj stfld ldarg.0 newobj stfld ldarg.0 call ldarg.0 newobj stfld "
          "ldtoken call call callvirt stloc.1 br ldloc.1 callvirt unbox.any stloc.0 newobj "
          "stloc.2 ldloc.2 ldloc.0 stfld ldarg.0 ldfld ldloc.2 callvirt ldloc.1 callvirt "
          "brtrue leave ldloc.1 isinst dup stloc.3 brfalse ldloc.3 callvirt endfinally ret",
          {1:0x0a00068c,2:0x04001809,4:0x0a00068d,5:0x0400180b,7:0x0a00018c,
           9:0x0a00068d,10:0x0400180b,11:0x020002ee,12:0x0a000366,13:0x0a0004f5,
           14:0x0a00068e,18:0x0a00018a,19:0x020002ee,21:0x06000f08,25:0x0400180c,
           27:0x0400180b,29:0x0a00068f,31:0x0a00049f,35:0x01000094,40:0x0a00016b},
          {16:30,32:17,33:42,38:41})
    check_opcodes(map_, "ldarg.0 ldc.i4.3 stfld ldarg.0 call ldarg.0 newobj stfld ret",
                  {2:0x04001821,4:0x0a00018c,6:0x0a000693,7:0x04001822})
    check_opcodes(level,
          "ldarg.0 call ldarg.0 newobj stfld call stloc.1 ldc.i4.0 stloc.2 br ldloc.1 ldloc.2 "
          "ldelem.i4 stloc.0 ldloc.0 newobj stloc.3 ldloc.3 ldloc.0 stfld ldarg.0 ldfld ldloc.3 "
          "callvirt ldloc.2 ldc.i4.1 add stloc.2 ldloc.2 ldloc.1 ldlen conv.i4 blt ret",
          {1:0x0a00018c,3:0x0a000697,4:0x04001824,5:0x2b00007e,15:0x06000f12,
           19:0x04001825,21:0x04001824,23:0x0a000698}, {9:28,32:10})
    fixed = (
        (0x06000ef7,coin,((1,0x9467d,0x68c,0x04001809),(4,0x94688,0x68d,0x0400180b),
                       (9,0x94699,0x68d,0x0400180b),(29,0x946dd,0x68f,0x0400180b))),
        (0x06000f0d,map_,((6,0x94e45,0x693,0x04001822),)),
        (0x06000f10,level,((3,0x94edb,0x697,0x04001824),(23,0x94f0b,0x698,0x04001824))),
    )
    sites = {}
    for method, code, slots in fixed:
        for i, offset, member, field in slots:
            need(code[i].offset==offset,"progress_startup_list_site_changed")
            sites[(method,offset)]=(0x0a000000|member,field)
    return sites


def prove_original_progress_startup(md, game, mono_methods):
    t=md.game.net.mdtables
    layouts=prove_managers(md,t)
    path=md.directory/CLR
    need(path.is_file() and not path.is_symlink(),"progress_startup_linked_mono_missing")
    mono=md.load(path)
    mt=mono.net.mdtables
    clr=at(mt,"Assembly",1)
    tref=at(t,"TypeRef",1)
    clist=at(mt,"TypeDef",LIST)
    need(identity(clr)[-1].hex()=="b77a5c561934e089"
         and type_name(tref)==type_name(clist)=="System.Collections.Generic.List`1"
         and same_assembly(tref.ResolutionScope,clr,"mscorlib")
         and [g.Number for g in rows(mt,"GenericParam") if g.Owner.row is clist]==[0],
         "progress_startup_wrong_list_scope")
    for rid,name,field,spec in LIST_MEMBERS:
        need(layouts["closed_list_slots"][f"0x{field:08x}"]["spec"]==spec,
             "progress_startup_wrong_bound_field")
        check_member(t,rid,name,"200001" if name==".ctor" else "2001011300",spec)
    for rid,cls,name,sig in (
        (0x18c,"System.Object",".ctor","200001"),
        (0x366,"System.Type","GetTypeFromHandle","0001126d1182ad"),
        (0x4f5,"System.Enum","GetValues","0001128235126d"),
        (0x68e,"System.Array","GetEnumerator","20001251"),
        (0x18a,"System.Collections.IEnumerator","get_Current","20001c"),
        (0x49f,"System.Collections.IEnumerator","MoveNext","200002"),
        (0x16b,"System.IDisposable","Dispose","200001"),
    ):
        signed_member(t,clr,rid,cls,name,sig)
    disposable=at(t,"TypeRef",0x94)
    need(type_name(disposable)=="System.IDisposable" and same_assembly(disposable.ResolutionScope,clr,"mscorlib"),
         "progress_startup_wrong_disposable_scope")
    player=at(t,"TypeDef",0x40b)
    from_fields={id(e.row) for e in player.FieldList}
    from_sigs=("06129048","06129048","0612905c","06129060")
    for (_,_,fid,_), signature in zip(PARENT_SITES,from_sigs):
        row=at(t,"Field",fid&0xffffff)
        need(id(row) in from_fields and not row.Flags.fdStatic and not row.Flags.fdHasFieldRVA
             and blob(row.Signature).hex()==signature,"progress_startup_wrong_parent_field")
    parent,_=exact_body(md.game,game,0x40b,0xe82,".ctor","200001")
    coin=exact_body_with_eh(md.game,game,0x412,0xef7,".ctor","200001")
    map_,_=exact_body(md.game,game,0x417,0xf0d,".ctor","200001")
    level,_=exact_body(md.game,game,0x418,0xf10,".ctor","200001")
    loc={"coin":"0704118bb8125112904c128251","map":"","level":"0704118bb81d118bb808129064"}
    for rid, key in ((0xef7,"coin"),(0xf0d,"map"),(0xf10,"level")):
        rec=game[0x06000000|rid]
        raw=at(t,"MethodDef",rid)
        f,i=raw.Flags,raw.ImplFlags
        need(f.mdPublic and f.mdRTSpecialName and f.mdSpecialName and not f.mdStatic
             and not f.mdVirtual and not f.mdAbstract and not f.mdPinvokeImpl
             and i.miIL and i.miManaged and not i.miInternalCall and int(raw.Rva)>0,
             "progress_startup_wrong_ctor_flags")
        body=CilMethodBody(_DnfileMethodBodyReader(md.game,raw))
        need((rec.get("local_signature_hex") or "")==loc[key] and rec.get("is_static") is False
             and rec.get("init_locals") is bool(loc[key]) and bool(body.flags.InitLocals) is bool(loc[key]),
             "progress_startup_wrong_locals")
    eh=game[0x06000ef7]["exception_handlers"]
    need(eh==[{"handler_type":"2","try_start":60,"try_end":118,"handler_start":118,"handler_end":138}],
         "progress_startup_wrong_original_finally")
    sites=verify_shapes(parent,coin,map_,level)
    prove_mono_storage(mono,mono_methods)
    exact_growth_bodies(mono,mono_methods)
    verify_resize_inner(mono,mono_methods)
    return {"layouts":layouts, "list_sites":sites, "parent_sites":PARENT_SITES,
            "coin_constructor_requires_enumerator_and_finally": True,
            "level_constructor_requires_managed_enum_values": True,
            "proves_runtime_enumeration": False}
