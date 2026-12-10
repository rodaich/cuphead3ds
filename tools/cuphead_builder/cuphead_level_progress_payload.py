"""Raw-verified storage for the original per-level coin and progress records."""
from hashlib import sha256
import json

try:
    from .cuphead_collision_layout import blob, rows, table_name, type_name
    from .cuphead_playerdata_layout import GAME, at, signed_mscorlib
    from .cuphead_playerinput_layout import coded_index
except ImportError:
    from cuphead_collision_layout import blob, rows, table_name, type_name
    from cuphead_playerdata_layout import GAME, at, signed_mscorlib
    from cuphead_playerinput_layout import coded_index


SPECS = {
    0x413: ("LevelAndCoins", 0xf08, "200001", "9a5b31c765b761befc605c5cd43b1bc376ab7c6a8b315c2de57ab8e1df91d2c3"),
    0x419: ("PlayerLevelDataObject", 0xf12, "200101118bb8", "12360f92a89e338fbb6435779bd35bc571d6e46e8a2dfaf4f7465c7f17881914"),
}
ENUMS = {0x2ee: "Levels", 0x493: "Mode", 0xb2e: "Grade"}


class ProgressLayoutError(ValueError):
    """Fixed private proof diagnostic."""


def need(test, label):
    if not test:
        raise ProgressLayoutError(label)


def pack(rid, fields, verify_enum):
    name, _, _, digest = SPECS[rid]
    fields = tuple(fields)
    proof = json.dumps([(rid, n, sig.hex()) for rid, n, sig in fields],
                       separators=(",",":"), ensure_ascii=True).encode()
    need(sha256(proof).hexdigest() == digest, "level_progress_field_order_changed")
    offset, packed = 0, {}
    token = f"0x{0x02000000+rid:08x}"
    for fid, field, sig in fields:
        width = 1 if sig == b"\x06\x02" else 4
        if sig[:2] == b"\x06\x11":
            coded, end = coded_index(sig, 2)
            need(coded&3 == 0 and end == len(sig) and coded>>2 in ENUMS,
                 "level_progress_wrong_enum_field")
            verify_enum(coded >> 2)
        else:
            need(sig in (b"\x06\x02", b"\x06\x08", b"\x06\x0c"),
                 "level_progress_wrong_scalar_field")
        offset = (offset+width-1)&-width
        packed[f"0x{0x04000000+fid:08x}"] = dict(owner=name, owner_token=token,
            symbol=name+"::"+field, signature_hex=sig.hex(), offset=offset)
        offset += width
    size = (offset+3)&-4
    for item in packed.values():
        item["object_size"] = size
    return packed, size


def prove_progress_payloads(md, tables):
    try:
        need(tables is md.game.net.mdtables, "level_progress_wrong_module")
        assembly = rows(tables, "Assembly")
        need(len(assembly)==1 and str(assembly[0].Name)==GAME.removesuffix(".dll"),
             "level_progress_wrong_module")
        defs = rows(tables, "TypeDef")
        methods = rows(tables, "MethodDef")
        fields = {id(f):i for i,f in enumerate(rows(tables,"Field"), 1)}

        def verify_enum(rid):
            enum = at(defs,rid)
            need(type_name(enum)==ENUMS[rid] and table_name(enum.Extends)=="TypeRef",
                 "level_progress_wrong_enum_scope")
            signed_mscorlib(md,enum.Extends.row,"System.Enum")
            val = [f.row for f in enum.FieldList if not f.row.Flags.fdStatic]
            need(len(val)==1 and str(val[0].Name)=="value__" and blob(val[0].Signature)==b"\x06\x08"
                 and val[0].Flags.fdRTSpecialName and val[0].Flags.fdSpecialName
                 and not val[0].Flags.fdHasFieldRVA and not val[0].Flags.fdLiteral,
                 "level_progress_wrong_enum_backing")

        offsets, sizes = {}, {}
        for rid,(name,mrid,ctor_sig,_) in SPECS.items():
            owner, ctor = at(defs,rid), at(methods,mrid)
            flags = owner.Flags
            need(type_name(owner)==name and flags.tdAutoLayout and not flags.tdExplicitLayout
                 and not flags.tdSequentialLayout and table_name(owner.Extends)=="TypeRef"
                 and not any(x.Parent.row is owner for x in rows(tables,"ClassLayout")),
                 "level_progress_wrong_object_layout")
            signed_mscorlib(md,owner.Extends.row,"System.Object")
            need(any(m.row is ctor for m in owner.MethodList) and str(ctor.Name)==".ctor"
                 and ctor.Rva>0 and blob(ctor.Signature).hex()==ctor_sig and
                 ctor.Flags.mdSpecialName and ctor.Flags.mdRTSpecialName and not ctor.Flags.mdStatic,
                 "level_progress_wrong_constructor")
            fs = []
            last = 0
            for item in owner.FieldList:
                field = item.row
                fid = fields.get(id(field),0)
                ff = field.Flags
                need(fid>last and not ff.fdStatic and not ff.fdHasFieldRVA and not ff.fdLiteral,
                     "level_progress_wrong_field")
                fs.append((fid, str(field.Name), blob(field.Signature)))
                last = fid
            laid, size = pack(rid,fs,verify_enum)
            offsets.update(laid)
            sizes[f"0x{0x02000000+rid:08x}"] = size
        return {"fields":offsets,"object_sizes":sizes}
    except ProgressLayoutError:
        raise
    except Exception:
        raise ProgressLayoutError("level_progress_original_metadata_unavailable") from None
