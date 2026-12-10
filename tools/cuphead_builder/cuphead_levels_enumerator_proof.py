"""Authenticated legacy Mono Array.SimpleEnumerator semantics; no Enum value data."""
try:
    from .cuphead_collision_layout import rows, table_name, type_name
    from .cuphead_playerdata_layout import signed_mscorlib
    from .cuphead_transform_list_proof import CLR, at, exact_body, exact_method
except ImportError:
    from cuphead_collision_layout import rows, table_name, type_name
    from cuphead_playerdata_layout import signed_mscorlib
    from cuphead_transform_list_proof import CLR, at, exact_body, exact_method


class LevelsEnumeratorProofError(ValueError):
    pass


def need(condition, reason):
    if not condition:
        raise LevelsEnumeratorProofError(reason)


def verify_interface_tree(tables, start):
    """Walk direct same-module InterfaceImpl only, failing on an unknown edge."""
    impls = rows(tables, "InterfaceImpl")
    visited, active, names = set(), set(), set()

    def visit(cls):
        key=id(cls)
        need(key not in active, "levels_cursor_interface_cycle")
        if key in visited:
            return
        active.add(key)
        for entry in impls:
            if entry.Class.row is cls:
                need(table_name(entry.Interface)=="TypeDef" and entry.Interface.row.Flags.tdInterface,
                     "levels_cursor_unknown_interface_scope")
                iface=entry.Interface.row
                names.add(type_name(iface))
                visit(iface)
        active.remove(key)
        visited.add(key)

    visit(start)
    need("System.Collections.IEnumerator" in names and "System.IDisposable" not in names,
         "levels_cursor_unexpected_interfaces")


def prove_levels_enumerator(md, mono_audit):
    try:
        game=md.game.net.mdtables
        levels=at(game,"TypeDef",0x2ee)
        need(type_name(levels)=="Levels" and table_name(levels.Extends)=="TypeRef","levels_cursor_wrong_enum")
        _, t=signed_mscorlib(md,levels.Extends.row,"System.Enum")
        mono=md.load(md.directory/CLR)
        need(mono.net.mdtables is t,"levels_cursor_wrong_linked_mono")
        obj, array, cursor=(at(t,"TypeDef",r) for r in (2,0x29,0x2b))
        need(type_name(obj)=="System.Object" and getattr(obj.Extends,"row_index",0)==0 and
             type_name(array)=="System.Array" and type_name(cursor)=="SimpleEnumerator" and
             table_name(cursor.Extends)=="TypeDef" and cursor.Extends.row is obj and
             sum(x.NestedClass.row is cursor and x.EnclosingClass.row is array for x in rows(t,"NestedClass"))==1,
             "levels_cursor_wrong_scope")
        verify_interface_tree(t,cursor)
        exact_body(mono,mono_audit,0x29,0x416,"GetEnumerator","2000125c",
                   "ldarg.0 newobj ret",{1:0x06000489})
        exact_body(mono,mono_audit,0x2b,0x489,".ctor","2001011280a4",
                   "ldarg.0 call ldarg.0 ldarg.1 stfld ldarg.0 ldc.i4.m1 stfld ldarg.0 ldarg.1 callvirt stfld ret",
                   {1:0x06000001,4:0x0400006a,7:0x0400006b,10:0x06000405,11:0x0400006c})
        exact_body(mono,mono_audit,0x2b,0x48a,"get_Current","20001c",
                   "ldarg.0 ldfld ldc.i4.0 bge ldstr call newobj throw ldarg.0 ldfld ldarg.0 ldfld blt ldstr "
                   "call newobj throw ldarg.0 ldfld ldarg.0 ldfld callvirt ret",
                   {1:0x0400006b,5:0x060006da,6:0x06003eeb,9:0x0400006b,11:0x0400006c,14:0x060006da,
                    15:0x06003eeb,18:0x0400006a,20:0x0400006b,21:0x0600040e},{3:8,12:17})
        exact_body(mono,mono_audit,0x2b,0x48b,"MoveNext","200002",
                   "ldarg.0 ldfld ldarg.0 ldfld bge ldarg.0 dup ldfld ldc.i4.1 add stfld ldarg.0 ldfld ldarg.0 "
                   "ldfld bge ldc.i4.1 ret ldc.i4.0 ret",
                   {1:0x0400006b,3:0x0400006c,7:0x0400006b,10:0x0400006b,12:0x0400006b,14:0x0400006c},
                   {4:11,15:18})
        native=exact_method(t,0x29,0x40e,"GetValueImpl","20011c08")
        need(not native.Rva and native.ImplFlags.miInternalCall,"levels_cursor_value_boundary_changed")
        return {"levels_cursor_il_verified":True, "implements_idisposable":False,
                "value_impl_is_native":True, "boxing_identity_verified":False}
    except LevelsEnumeratorProofError:
        raise
    except Exception:
        raise LevelsEnumeratorProofError("levels_cursor_unverified_linked_metadata") from None
