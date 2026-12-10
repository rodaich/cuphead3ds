"""Authenticate the exact closed value-list constructors used by original PlayerData."""

try:
    from .cuphead_collision_layout import Metadata, blob, identity, rows, table_name, type_name
    from .cuphead_playerdata_layout import signed_mscorlib
    from .cuphead_puzzle_list_remove_proof import PuzzleListRemoveProofError, prove_puzzle_native_remove
    from .cuphead_transform_list_proof import (
        GAME, CLR, LIST, TransformListProofError, at, exact_body, exact_method, mono_member, same_assembly,
    )
except ImportError:
    from cuphead_collision_layout import Metadata, blob, identity, rows, table_name, type_name
    from cuphead_playerdata_layout import signed_mscorlib
    from cuphead_puzzle_list_remove_proof import PuzzleListRemoveProofError, prove_puzzle_native_remove
    from cuphead_transform_list_proof import (
        GAME, CLR, LIST, TransformListProofError, at, exact_body, exact_method, mono_member, same_assembly,
    )

OWNER, ZONE = 0x40b, 0x933
ZONE_CTOR, PUZZLE_INIT = 0x06000e82, 0x06000e89
ZONE_MEMBER, INT32_MEMBER = 0x67c, 0x183
USED_ZONES = 0x040017d2
MONO_OBJECT = 0x2
LIST_NAME = "System.Collections.Generic.List`1"
ZONE_SPEC = "1512050111a4cc"
INT32_SPEC = "1512050108"
INT32_SITES = {
    "ctor": (INT32_MEMBER, ".ctor", "200001", (0,)),
    "add": (0x184, "Add", "2001011300", tuple(range(4,26,3))),
    "count": (0x185, "get_Count", "200008", (39,)),
    "item": (0x186, "get_Item", "2001130008", (47,52)),
    "remove": (0x24f, "Remove", "2001021300", (53,)),
}


class PlayerDataListProofError(ValueError):
    """Fixed reason string suitable for private CI."""


def need(ok, reason):
    if not ok:
        raise PlayerDataListProofError(reason)


def raw_token(ins):
    return getattr(ins.operand,"value",None)


def scoped_site(raw, position, rid, offset=None):
    need(position<len(raw) and raw_token(raw[position])==(0x0a000000|rid)
         and (offset is None or raw[position].offset==offset),
         "playerdata_list_original_site_changed")
    return int(raw[position].offset)


def check_member(tables,rid,name,sig,closed_spec):
    actual=at(tables,"MemberRef",rid)
    need(str(actual.Name)==name and blob(actual.Signature).hex()==sig
         and table_name(actual.Class)=="TypeSpec" and blob(actual.Class.row.Signature).hex()==closed_spec,
         "playerdata_list_wrong_closed_member")


def prove_puzzle_sites(raw):
    # Each constant precedes its own original Add call. Do not collapse the
    # mutation sequence or preseed a shared list.
    need(len(raw)==66 and raw[0].opcode.name=="newobj"
         and all(raw[i].opcode.name=="callvirt" for label,(*_,sites) in INT32_SITES.items()
                 if label!="ctor" for i in sites),"playerdata_list_wrong_puzzle_sites")
    need(all(raw[3+3*n].opcode.name==f"ldc.i4.{n}" for n in range(8)),
         "playerdata_list_wrong_puzzle_add_order")
    return {key:tuple(scoped_site(raw,i,rid,0x926ac if key=="ctor" else None) for i in indices)
            for key,(rid,_,_,indices) in INT32_SITES.items()}


def prove_puzzle_array(md,tables,raw):
    positions={
        31:(0x926ef,"ldc.i4.3",None), 32:(0x926f0,"newarr",0x01000090),
        33:(0x926f5,"stfld",0x040017cf), 43:(0x9270f,"ldfld",0x040017cf),
        48:(0x9271c,"stelem.i4",None), 61:(0x92731,"ldfld",0x040017cf),
        62:(0x92736,"ldlen",None),
    }
    need(len(raw)==66 and all((raw[i].offset,raw[i].opcode.name,raw_token(raw[i]))==shape
         for i,shape in positions.items()),"playerdata_list_wrong_puzzle_array_sites")
    signed_mscorlib(md,at(tables,"TypeRef",0x90),"System.Int32")
    field=at(tables,"Field",0x17cf)
    owner=at(tables,"TypeDef",OWNER)
    need(any(e.row is field for e in owner.FieldList) and str(field.Name)=="curseCharmPuzzleOrder"
         and not field.Flags.fdStatic and blob(field.Signature).hex()=="061d08",
         "playerdata_list_wrong_puzzle_array_field")
    return {"element":0x01000090,"field":0x040017cf,"count":3,
            "sites":tuple(shape[0] for i,shape in positions.items() if i!=31)}


def check_mono_object(tables, cls):
    # TypeDef RID 1 is <Module>; the first MethodDef belongs to RID 2.
    obj=at(tables,"TypeDef",MONO_OBJECT)
    base=cls.Extends
    need(type_name(obj)=="System.Object" and getattr(obj.Extends,"row_index",0)==0
         and table_name(base)=="TypeDef" and base.row_index==MONO_OBJECT
         and base.row is obj, "playerdata_list_wrong_mono_object")
    exact_method(tables,MONO_OBJECT,1,".ctor","200001")


def prove_mono_storage(mono, mono_methods):
    tables=mono.net.mdtables
    cls=at(tables,"TypeDef",LIST)
    fields={str(f.row.Name):f.row for f in cls.FieldList}
    need(len(cls.FieldList)==len(fields)==5 and set(fields)=={
         "DefaultCapacity","_items","_size","_version","EmptyArray"},
         "playerdata_list_wrong_mono_field_set")
    for name,sig,static in (("_items","061d1300",False),("_size","0608",False),
                            ("_version","0608",False),("EmptyArray","061d1300",True)):
        f=fields[name]
        need(blob(f.Signature).hex()==sig and f.Flags.fdStatic==static
             and not f.Flags.fdLiteral and not f.Flags.fdHasFieldRVA
             and f.Flags.fdInitOnly==(name=="EmptyArray"),
             "playerdata_list_wrong_mono_field_shape")
    for rid,name,sig in ((0xf1,"EmptyArray","061d1300"),(0xed,"EmptyArray","061d1300"),
                         (0xf2,"_items","061d1300"),(0xf7,"_size","0608")):
        mono_member(tables,rid,LIST,name,sig,b"\x01\x13\x00")
    need(blob(at(tables,"TypeSpec",0x8e).Signature).hex()=="1300",
         "playerdata_list_wrong_mono_empty_type")
    check_mono_object(tables,cls)
    for owner,rid,name,sig,ops,tokens,static in (
        (MONO_OBJECT,1,".ctor","200001","ret",{},False),
        (LIST,0xd09,".ctor","200001","ldarg.0 call ldarg.0 ldsfld stfld ret",
         {1:0x06000001,3:0x0a0000f1,4:0x0a0000f2},False),
        (LIST,0xd0d,".cctor","000001","ldc.i4.0 newarr stsfld ret",
         {1:0x1b00008e,2:0x0a0000ed},True),
        (LIST,0xd5b,"get_Count","200008","ldarg.0 ldfld ret",{1:0x0a0000f7},False),
    ):
        method=exact_method(tables,owner,rid,name,sig)
        need(method.Flags.mdStatic==static and (name=="get_Count" or
             method.Flags.mdSpecialName and method.Flags.mdRTSpecialName),
             "playerdata_list_wrong_mono_method_flags")
        exact_body(mono,mono_methods,owner,rid,name,sig,ops,tokens)


def prove_puzzle_native_prefix(mono,mono_methods):
    """Bind only valid Add/Count/index paths of the exact signed Mono List."""
    # Imported lazily: the inventory proof also shares prove_mono_storage.
    if __package__:
        from .cuphead_playerinventory_layout import verify_resize_inner
        from .cuphead_transform_list_growth_probe import exact_growth_bodies
    else:
        from cuphead_playerinventory_layout import verify_resize_inner
        from cuphead_transform_list_growth_probe import exact_growth_bodies
    exact_growth_bodies(mono,mono_methods)
    verify_resize_inner(mono,mono_methods)
    exact_body(mono,mono_methods,LIST,0xd5c,"get_Item","2001130008",
               "ldarg.1 ldarg.0 ldfld blt.un ldstr newobj throw ldarg.0 ldfld ldarg.1 ldelem ret",
               {2:0x0a0000f7,5:0x06003b1c,8:0x0a0000f2,10:0x1b00008e},{3:7})
    return {"closed_spec":INT32_SPEC,"first_capacity":4,"second_capacity":8,
            "mono_tokens":(0x06000d1d,0x06000d5b,0x06000d5c),
            "managed_exception_dispatch":False,"remove_authenticated":False}


def prove_playerdata_lists(md,tables,game,mono_methods):
    try:
        need(tables is md.game.net.mdtables,"playerdata_list_wrong_game_module")
        asm=rows(tables,"Assembly")
        need(len(asm)==1 and str(asm[0].Name)=="Assembly-CSharp","playerdata_list_wrong_game_module")
        original_mono=md.directory/CLR
        need(original_mono.is_file() and not original_mono.is_symlink(),"playerdata_list_missing_linked_mono")
        mono=md.load(original_mono)
        mt=mono.net.mdtables
        linked=rows(mt,"Assembly")
        ref=at(tables,"TypeRef",1)
        owner=at(mt,"TypeDef",LIST)
        need(len(linked)==1 and identity(linked[0])[-1].hex()=="b77a5c561934e089"
             and type_name(ref)==type_name(owner)==LIST_NAME
             and same_assembly(ref.ResolutionScope,linked[0],"mscorlib")
             and [g.Number for g in rows(mt,"GenericParam")
                  if table_name(g.Owner)=="TypeDef" and g.Owner.row is owner]==[0],
             "playerdata_list_wrong_signed_generic_scope")

        zone=at(tables,"TypeDef",ZONE)
        need(type_name(zone)=="Zone" and table_name(zone.Extends)=="TypeRef",
             "playerdata_list_wrong_zone_enum")
        signed_mscorlib(md,zone.Extends.row,"System.Enum")
        ints=[edge.row for edge in zone.FieldList if not edge.row.Flags.fdStatic]
        need(len(ints)==1 and str(ints[0].Name)=="value__" and blob(ints[0].Signature).hex()=="0608"
             and ints[0].Flags.fdSpecialName and ints[0].Flags.fdRTSpecialName
             and not ints[0].Flags.fdLiteral and not ints[0].Flags.fdHasFieldRVA,
             "playerdata_list_wrong_zone_storage")

        player=at(tables,"TypeDef",OWNER)
        field=at(tables,"Field",USED_ZONES&0xffffff)
        need(type_name(player)=="PlayerData" and str(field.Name)=="usedChessBossZones"
             and not field.Flags.fdStatic and blob(field.Signature).hex()=="06"+ZONE_SPEC
             and any(x.row is field for x in player.FieldList),"playerdata_list_wrong_zone_backing_slot")
        check_member(tables,ZONE_MEMBER,".ctor","200001",ZONE_SPEC)
        ctor,_=exact_body(md.game,game,OWNER,ZONE_CTOR&0xffffff,".ctor","200001")
        need([i.opcode.name for i in ctor[:3]]==["ldarg.0","newobj","stfld"]
             and raw_token(ctor[2])==USED_ZONES,"playerdata_list_zone_store_order")
        zone_site=scoped_site(ctor,1,ZONE_MEMBER,0x92525)

        for rid,name,sig,_ in INT32_SITES.values():
            check_member(tables,rid,name,sig,INT32_SPEC)
        puzzle,_=exact_body(md.game,game,OWNER,PUZZLE_INIT&0xffffff,"CreateCursePuzzleVariables","200001")
        puzzle_sites=prove_puzzle_sites(puzzle)
        prove_mono_storage(mono,mono_methods)
        result={"original_playerdata_lists_verified":True,
                "zone_ctor_method":ZONE_CTOR,"zone_ctor_site":zone_site,"zone_ctor_member":0x0a000000|ZONE_MEMBER,
                "zone_element_type":0x02000000|ZONE,"zone_store_field":USED_ZONES,
                "puzzle_init_method":PUZZLE_INIT,"puzzle_int32_sites":puzzle_sites,
                "puzzle_array":prove_puzzle_array(md,tables,puzzle),
                "mono_ctor":0x06000d09,"mono_cctor":0x06000d0d,"mono_get_count":0x06000d5b,
                "element_width":4,"element_has_references":False,
                "initial_count":0,"initial_capacity":0,"initial_version":0,
                "puzzle_native_prefix":prove_puzzle_native_prefix(mono,mono_methods),
                "covers_mutator_runtime":False,"covers_save_loading":False}
        try:
            result["puzzle_native_remove"]=prove_puzzle_native_remove(mono,mono_methods)
        except (PuzzleListRemoveProofError,TransformListProofError,KeyError):
            pass  # Refuse Remove without silently widening the signed prefix.
        return result
    except PlayerDataListProofError:
        raise
    except TransformListProofError as exc:
        # Imported helper produces only fixed labels, but no arbitrary context.
        known={"transform_list_original_body_disagrees_with_audit","transform_list_wrong_original_method",
               "transform_list_original_opcode_shape_changed","transform_list_wrong_original_operand"}
        raise PlayerDataListProofError(str(exc) if str(exc) in known else "playerdata_list_mono_proof_rejected") from None
    except Exception:
        raise PlayerDataListProofError("playerdata_list_original_metadata_unavailable") from None
