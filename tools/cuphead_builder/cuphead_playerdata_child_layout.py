"""Canonical ARM32 layouts of four original PlayerData child types.

The two pairs are storage and original-constructor dependencies only, not a
save backend. Mandatory shape/origin checks run against the private raw DLL.
"""
import hashlib
import json

try:
    from .cuphead_collision_layout import blob, rows, table_name, type_name
    from .cuphead_playerdata_layout import GAME, at, signed_mscorlib
    from .cuphead_playerinput_layout import coded_index
except ImportError:
    from cuphead_collision_layout import blob, rows, table_name, type_name
    from cuphead_playerdata_layout import GAME, at, signed_mscorlib
    from cuphead_playerinput_layout import coded_index


class ChildLayoutError(ValueError):
    """Only fixed reason strings may escape private validation."""


# TypeDef RID: canonical name, constructor MethodDef RID, field digest.
TYPES = {
    0x40e: ("PlayerLoadouts", 0xee2, "657af328d8029e6dfec667af2ad3129d8daa0dedb379ec70807981eda67e77e6"),
    0x40f: ("PlayerLoadout", 0xee5, "41d2ba32188887f83c04e7ccfdaa8f7f58cbf8f50074c969944af9c8a4063a03"),
    0x41a: ("PlayerStats", 0xf13, "58b427e5dc1c0c335adce6c856c7e2a346cc58d1915cc6eb7d7396d1e736a067"),
    0x41b: ("PlayerStat", 0xf15, "f8d3756f26e15ec2a15048bae08eb7d83f43fc616bda56cb47cccdb49a48c221"),
}
ENUMS = {0x357: "Weapon", 0x358: "Super", 0x359: "Charm"}


def need(condition, reason):
    if not condition:
        raise ChildLayoutError(reason)


def payload(rid, field_rows, check_enum):
    name, _, expected = TYPES[rid]
    records = tuple(field_rows)
    data = json.dumps([(r,n,s.hex()) for r,n,s in records],separators=(",",":"),
                      ensure_ascii=True).encode()
    need(hashlib.sha256(data).hexdigest()==expected,"playerdata_child_field_order_changed")
    offsets, refs = {}, {}
    offset = 0
    for field, field_name, signature in records:
        if signature == b"\x06\x02":
            width = 1
        elif signature == b"\x06\x08":
            width = 4
        else:
            need(signature[:2] in (b"\x06\x11", b"\x06\x12"),
                 "playerdata_child_wrong_field_shape")
            coded, end = coded_index(signature, 2)
            target = coded >> 2
            need(coded&3==0 and end==len(signature),"playerdata_child_wrong_field_scope")
            width = 4
            if signature[1] == 0x11:
                check_enum(target)
            else:
                need((rid,target) in ((0x40e,0x40f),(0x41a,0x41b)),
                     "playerdata_child_wrong_field_target")
                refs[field] = f"0x{0x02000000+target:08x}"
        offset = (offset+width-1)&-width
        offsets[field] = {"owner":name,"owner_token":f"0x{0x02000000+rid:08x}",
                          "symbol":name+"::"+field_name,"signature_hex":signature.hex(),
                          "offset":offset}
        offset += width
    total = (offset+3)&-4
    for record in offsets.values():
        record["object_size"] = total
    return total, offsets, refs


def prove_playerdata_child_layouts(md,tables):
    try:
        need(tables is md.game.net.mdtables,"playerdata_child_wrong_module")
        asm, defs = rows(tables,"Assembly"),rows(tables,"TypeDef")
        need(len(asm)==1 and str(asm[0].Name)==GAME.removesuffix(".dll"),
             "playerdata_child_wrong_module")
        fids = {id(f):i for i,f in enumerate(rows(tables,"Field"),1)}
        methods, explicit = rows(tables,"MethodDef"), rows(tables,"ClassLayout")

        def check_enum(rid):
            cls = at(defs,rid)
            need(rid in ENUMS and type_name(cls)==ENUMS[rid] and table_name(cls.Extends)=="TypeRef",
                 "playerdata_child_wrong_enum_type")
            signed_mscorlib(md,cls.Extends.row,"System.Enum")
            vals = [e.row for e in cls.FieldList if not e.row.Flags.fdStatic]
            need(len(vals)==1 and str(vals[0].Name)=="value__" and blob(vals[0].Signature)==b"\x06\x08"
                 and vals[0].Flags.fdRTSpecialName and vals[0].Flags.fdSpecialName
                 and not vals[0].Flags.fdHasFieldRVA,
                 "playerdata_child_wrong_enum_storage")

        all_fields, sizes, typed_refs = {}, {}, {}
        for rid,(name,mrid,_) in TYPES.items():
            cls, ctor = at(defs,rid),at(methods,mrid)
            flags = cls.Flags
            need(type_name(cls)==name and flags.tdAutoLayout and not flags.tdSequentialLayout
                 and not flags.tdExplicitLayout and table_name(cls.Extends)=="TypeRef"
                 and not any(x.Parent.row is cls for x in explicit),
                 "playerdata_child_wrong_object_shape")
            signed_mscorlib(md,cls.Extends.row,"System.Object")
            need(any(x.row is ctor for x in cls.MethodList) and str(ctor.Name)==".ctor"
                 and blob(ctor.Signature)==b"\x20\x00\x01" and ctor.Rva>0
                 and not ctor.Flags.mdStatic and ctor.Flags.mdSpecialName and ctor.Flags.mdRTSpecialName,
                 "playerdata_child_wrong_constructor")
            fs = []
            previous = 0
            for entry in cls.FieldList:
                f = entry.row
                frid = fids.get(id(f),0)
                need(frid>previous and not f.Flags.fdStatic and not f.Flags.fdHasFieldRVA
                     and not f.Flags.fdLiteral,"playerdata_child_wrong_declared_field")
                previous = frid
                fs.append((f"0x{0x04000000+frid:08x}",str(f.Name),blob(f.Signature)))
            size, packed, refs = payload(rid,fs,check_enum)
            all_fields.update(packed)
            typed_refs.update(refs)
            sizes[f"0x{0x02000000+rid:08x}"] = size
        return {"fields":all_fields,"object_sizes":sizes,"reference_slots":typed_refs}
    except ChildLayoutError:
        raise
    except Exception:
        raise ChildLayoutError("playerdata_child_original_metadata_unavailable") from None
