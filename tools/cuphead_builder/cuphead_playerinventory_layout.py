"""Authenticate the original PlayerInventories and PlayerInventory startup ABI."""
try:
    from .cuphead_collision_layout import blob, identity, rows, table_name, type_name
    from .cuphead_playerdata_layout import signed_mscorlib
    from .cuphead_playerdata_list_proof import check_member, prove_mono_storage
    from .cuphead_transform_list_proof import CLR, LIST, at, check_opcodes, exact_body, same_assembly
    from .cuphead_transform_list_growth_probe import exact_growth_bodies
except ImportError:
    from cuphead_collision_layout import blob, identity, rows, table_name, type_name
    from cuphead_playerdata_layout import signed_mscorlib
    from cuphead_playerdata_list_proof import check_member, prove_mono_storage
    from cuphead_transform_list_proof import CLR, LIST, at, check_opcodes, exact_body, same_assembly
    from cuphead_transform_list_growth_probe import exact_growth_bodies


class PlayerInventoryLayoutError(ValueError):
    pass


def need(ok, reason):
    if not ok:
        raise PlayerInventoryLayoutError(reason)


INVENTORIES, INVENTORY = 0x02000410, 0x02000411
INVENTORIES_CTOR, INVENTORY_CTOR = 0x06000eee, 0x06000ef0
WEAPON_ADD_MEMBER = 0x0a00067d
LISTS = (
    (0x02000357, "Weapon", 0x040013f4, 0x04001805, 0x0a000686, "15120501118d5c", 0x944fa),
    (0x02000358, "Super", 0x0400140d, 0x04001806, 0x0a000687, "15120501118d60", 0x94505),
    (0x02000359, "Charm", 0x04001418, 0x04001807, 0x0a000688, "15120501118d64", 0x94510),
)
FIELDS = {
    INVENTORIES: (
        (0x040017ff, "dummy", "0608", 0, "i4"),
        (0x04001800, "playerOne", "06129044", 4, INVENTORY),
        (0x04001801, "playerTwo", "06129044", 8, INVENTORY),
    ),
    INVENTORY: (
        (0x04001802, "STARTING_MONEY", "0608", None, None),
        (0x04001803, "money", "0608", 0, "i4"),
        (0x04001804, "newPurchase", "0602", 4, "bool"),
        (0x04001805, "_weapons", "06"+LISTS[0][5], 8, LISTS[0][5]),
        (0x04001806, "_supers", "06"+LISTS[1][5], 12, LISTS[1][5]),
        (0x04001807, "_charms", "06"+LISTS[2][5], 16, LISTS[2][5]),
    ),
}


def field_shape(tables, cls, spec, static=None):
    tok,name,sig,offset,_=spec
    is_static=offset is None if static is None else static
    f=at(tables,"Field",tok & 0xffffff)
    need(any(e.row is f for e in cls.FieldList) and str(f.Name)==name
         and blob(f.Signature).hex()==sig and f.Flags.fdStatic==is_static
         and f.Flags.fdLiteral==is_static and not f.Flags.fdHasFieldRVA,
         "inventory_wrong_field_storage")
    return f


def layout(md, tables, clr):
    result={}
    for token,name,size in ((INVENTORIES,"PlayerInventories",12),(INVENTORY,"PlayerInventory",20)):
        cls=at(tables,"TypeDef",token & 0xffffff)
        need(type_name(cls)==name and table_name(cls.Extends)=="TypeRef"
             and cls.Flags.tdAutoLayout and not cls.Flags.tdInterface
             and len(cls.FieldList)==len(FIELDS[token])
             and not any(r.Parent.row is cls for r in rows(tables,"ClassLayout"))
             and not any(g.Owner.row is cls for g in rows(tables,"GenericParam")),
             "inventory_wrong_layout_class")
        _, exact_clr=signed_mscorlib(md,cls.Extends.row,"System.Object")
        need(exact_clr is clr,"inventory_wrong_object_scope")
        facts={}
        for row, spec in zip(cls.FieldList,FIELDS[token]):
            need(row.row is field_shape(tables,cls,spec),"inventory_wrong_field_order")
            tok,_,_,offset,kind=spec
            if offset is not None:
                facts[tok]=(offset,kind)
        result[token]={"payload_size":size,"fields":facts}
    return result


def verify_ctor_offsets(ctor):
    need(tuple(ctor[pos].offset for pos in (6,9,12))==tuple(spec[-1] for spec in LISTS)
         and (ctor[17].offset,ctor[21].offset)==(0x94525,0x94535),
         "inventory_wrong_closed_site")
    need(tuple(ctor[pos].operand for pos in (16,20))==(1456773641,1457006169),
         "inventory_wrong_default_weapon_order")


def verify_resize_inner(mono, methods):
    tables=mono.net.mdtables
    need(type_name(at(tables,"TypeDef",0x29))=="System.Array"
         and type_name(at(tables,"TypeDef",0x682))=="System.Math"
         and blob(at(tables,"TypeSpec",0x1f).Signature).hex()=="1e00",
         "inventory_wrong_resize_element")
    exact_body(mono,methods,0x29,0x469,"Resize","10010301101d1e000808",
               "ldarg.2 ldc.i4.0 bge newobj throw ldarg.0 ldind.ref brtrue ldarg.0 ldarg.2 newarr stind.ref ret "
               "ldarg.0 ldind.ref ldlen conv.i4 ldarg.2 bne.un ret ldarg.2 newarr stloc.0 ldarg.0 ldind.ref "
               "ldloc.0 ldarg.2 ldarg.1 call call ldarg.0 ldloc.0 stind.ref ret",
               {3:0x06003b1b,10:0x1b00001f,21:0x1b00001f,28:0x06003f1a,29:0x06000435},{2:5,7:13,18:20})
    exact_body(mono,methods,0x682,0x3f1a,"Min","0002080808",
               "ldarg.0 ldarg.1 bge ldarg.0 br ldarg.1 ret",{}, {2:5,4:6})
    exact_body(mono,methods,0x29,0x435,"Copy","0003011280a41280a408",
               "ldarg.0 brtrue ldstr newobj throw ldarg.1 brtrue ldstr newobj throw ldarg.0 ldarg.0 ldc.i4.0 "
               "callvirt ldarg.1 ldarg.1 ldc.i4.0 callvirt ldarg.2 call ret",
               {3:0x06003b17,8:0x06003b17,13:0x0600040b,17:0x0600040b,19:0x06000436},{1:5,6:10})


def prove_inventory_startup(md, game, mono_methods):
    tables=md.game.net.mdtables
    need(str(at(tables,"Assembly",1).Name)=="Assembly-CSharp","inventory_wrong_game_scope")
    path=md.directory/CLR
    need(path.is_file() and not path.is_symlink(),"inventory_missing_linked_mono")
    mono=md.load(path)
    mt=mono.net.mdtables
    assembly=at(mt,"Assembly",1)
    clr_list=at(mt,"TypeDef",LIST)
    tref=at(tables,"TypeRef",1)
    need(identity(assembly)[-1].hex()=="b77a5c561934e089"
         and type_name(tref)==type_name(clr_list)=="System.Collections.Generic.List`1"
         and same_assembly(tref.ResolutionScope,assembly,"mscorlib")
         and [g.Number for g in rows(mt,"GenericParam") if g.Owner.row is clr_list]==[0],
         "inventory_wrong_signed_list_scope")
    base_ctor=at(tables,"MemberRef",0x18c)
    need(str(base_ctor.Name)==".ctor" and blob(base_ctor.Signature).hex()=="200001"
         and table_name(base_ctor.Class)=="TypeRef","inventory_wrong_object_ctor")
    _, exact_clr=signed_mscorlib(md,base_ctor.Class.row,"System.Object")
    need(exact_clr is mt,"inventory_wrong_object_ctor_scope")
    layouts=layout(md,tables,mt)
    for token,name,value,_,member,sig,_ in LISTS:
        enum=at(tables,"TypeDef",token & 0xffffff)
        need(type_name(enum)==name and table_name(enum.Extends)=="TypeRef"
             and sum(not f.row.Flags.fdStatic for f in enum.FieldList)==1, "inventory_wrong_enum_shape")
        _, exact_clr=signed_mscorlib(md,enum.Extends.row,"System.Enum")
        base=field_shape(tables,enum,(value,"value__","0608",0,"i4"))
        need(exact_clr is mt and base.Flags.fdRTSpecialName and base.Flags.fdSpecialName,
             "inventory_wrong_enum_scope")
        check_member(tables,member & 0xffffff,".ctor","200001",sig)
    check_member(tables,WEAPON_ADD_MEMBER & 0xffffff,"Add","2001011300",LISTS[0][5])

    player=at(tables,"TypeDef",0x40b)
    field_shape(tables,player,(0x040017e1,"inventories","06129040",0,INVENTORIES))
    body,_=exact_body(md.game,game,0x40b,0xe82,".ctor","200001")
    check_opcodes(body[9:12],"ldarg.0 newobj stfld",{1:INVENTORIES_CTOR,2:0x040017e1})
    need(body[10].offset==0x92542,"inventory_wrong_original_parent_site")
    exact_body(md.game,game,0x410,0xeee,".ctor","200001",
               "ldarg.0 newobj stfld ldarg.0 newobj stfld ldarg.0 call ret",
               {1:INVENTORY_CTOR,2:0x04001800,4:INVENTORY_CTOR,5:0x04001801,7:0x0a00018c})
    ctor,_=exact_body(md.game,game,0x411,0xef0,".ctor","200001",
                     "ldarg.0 call ldarg.0 ldc.i4.0 stfld ldarg.0 newobj stfld ldarg.0 newobj stfld ldarg.0 newobj "
                     "stfld ldarg.0 ldfld ldc.i4 callvirt ldarg.0 ldfld ldc.i4 callvirt ret",
                     {1:0x0a00018c,4:0x04001803,6:LISTS[0][4],7:LISTS[0][3],9:LISTS[1][4],10:LISTS[1][3],
                      12:LISTS[2][4],13:LISTS[2][3],15:LISTS[0][3],17:WEAPON_ADD_MEMBER,
                      19:LISTS[0][3],21:WEAPON_ADD_MEMBER})
    verify_ctor_offsets(ctor)
    prove_mono_storage(mono,mono_methods)
    exact_growth_bodies(mono,mono_methods)
    verify_resize_inner(mono,mono_methods)
    return {"layouts":layouts, "closed_list_ctors":{e[-1]: (e[4], e[0], e[5]) for e in LISTS},
            "weapon_add_sites":(0x94525,0x94535), "weapon_initial_growth_capacity":4,
            "supports_general_runtime_list":False}


def enroll_inventory_startup(proof, fields, refs, object_sizes):
    """Install the exact layout derived above before emitting constructor code."""
    for owner,name in ((INVENTORIES,"PlayerInventories"),(INVENTORY,"PlayerInventory")):
        owner_key=f"0x{owner:08x}"
        size=proof["layouts"][owner]["payload_size"]
        object_sizes[owner_key]=size
        refs[owner_key]=name
        for token,label,signature,_,_ in FIELDS[owner]:
            fact=proof["layouts"][owner]["fields"].get(token)
            if fact is not None:
                fields[f"0x{token:08x}"]={"owner":name,"owner_token":owner_key,"symbol":name+"::"+label,
                                           "signature_hex":signature,"object_size":size,"offset":fact[0]}
