"""Authenticated reference slots for three original PlayerData managers."""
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


MANAGERS = {
    0x412: ("PlayerCoinManager", 0xef7, "2335782b55547cdcda028a2313400508da50c04ad3770740c04046d08030fe3d"),
    0x417: ("MapDataManager", 0xf0d, "d4e408e72b97abf0242dbeb20a6172f23967ea412f2cecac6d1732eced96e3e1"),
    0x418: ("PlayerLevelDataManager", 0xf10, "8e6be6f8f88fb2b279d1b4b72683d5c938fc8fb10b1d787f37b8746e82cb0518"),
}
TARGETS = {0x413:"LevelAndCoins",0x414:"PlayerCoinProperties",0x415:"MapData",
           0x419:"PlayerLevelDataObject"}


class ProgressManagerError(ValueError):
    """Fixed private metadata-validator diagnostic."""


def need(test,label):
    if not test:
        raise ProgressManagerError(label)


def pack(rid, fields, verify_list, verify_scenes):
    name, _, expected = MANAGERS[rid]
    fs = tuple(fields)
    data = json.dumps([(fid,n,s.hex()) for fid,n,s in fs],separators=(",",":"),
                      ensure_ascii=True).encode()
    need(sha256(data).hexdigest()==expected,"progress_manager_original_field_order_changed")
    result, references = {}, {}
    offset = 0
    for fid, field, sig in fs:
        width = 1 if sig == b"\x06\x02" else 4
        token = f"0x{0x04000000+fid:08x}"
        if sig.startswith(b"\x06\x15\x12"):
            ref, pos = coded_index(sig,3)
            arity, pos = coded_index(sig,pos)
            need(ref&3==1 and arity==1 and sig[pos:pos+1]==b"\x12","progress_manager_wrong_list_shape")
            arg, end = coded_index(sig,pos+1)
            need(arg&3==0 and arg>>2 in TARGETS and end==len(sig),"progress_manager_wrong_list_argument")
            verify_list(ref>>2,arg>>2)
            references[token] = {"spec":sig[1:].hex(),"element":f"0x{0x02000000+(arg>>2):08x}"}
        elif sig == bytes.fromhex("06118be0") and rid==0x417:
            verify_scenes()
        else:
            need(sig in (b"\x06\x02",b"\x06\x08"),"progress_manager_unknown_field_storage")
        offset = (offset+width-1)&-width
        result[token] = {"owner":name,"owner_token":f"0x{0x02000000+rid:08x}",
                         "symbol":name+"::"+field,"signature_hex":sig.hex(),"offset":offset}
        offset += width
    size = (offset+3)&-4
    for field in result.values():
        field["object_size"] = size
    return size, result, references


def prove_managers(md,tables):
    try:
        need(tables is md.game.net.mdtables,"progress_manager_wrong_module")
        assembly = rows(tables,"Assembly")
        need(len(assembly)==1 and str(assembly[0].Name)==GAME.removesuffix(".dll"),
             "progress_manager_wrong_module")
        defs, refs = rows(tables,"TypeDef"), rows(tables,"TypeRef")
        fids={id(f):i for i,f in enumerate(rows(tables,"Field"),1)}
        constructor_rows = rows(tables,"MethodDef")

        def verify_list(ref,arg):
            generic, linked = signed_mscorlib(md, at(refs,ref),"System.Collections.Generic.List`1")
            params=[p for p in rows(linked,"GenericParam") if table_name(p.Owner)=="TypeDef" and p.Owner.row is generic]
            target=at(defs,arg)
            need(len(params)==1 and params[0].Number==0 and type_name(target)==TARGETS[arg]
                 and table_name(target.Extends)=="TypeRef" and not target.Flags.tdInterface,
                 "progress_manager_wrong_closed_list")
            signed_mscorlib(md,target.Extends.row,"System.Object")

        def verify_scenes():
            enum=at(defs,0x2f8)
            need(type_name(enum)=="Scenes" and table_name(enum.Extends)=="TypeRef",
                 "progress_manager_wrong_scenes_enum")
            signed_mscorlib(md,enum.Extends.row,"System.Enum")
            instance=[x.row for x in enum.FieldList if not x.row.Flags.fdStatic]
            need(len(instance)==1 and str(instance[0].Name)=="value__"
                 and blob(instance[0].Signature)==b"\x06\x08" and instance[0].Flags.fdRTSpecialName
                 and instance[0].Flags.fdSpecialName and not instance[0].Flags.fdHasFieldRVA,
                 "progress_manager_wrong_scenes_storage")

        sizes, fields, templates = {}, {}, {}
        for rid,(name,mrid,_) in MANAGERS.items():
            owner, method = at(defs,rid), at(constructor_rows,mrid)
            need(type_name(owner)==name and owner.Flags.tdAutoLayout and not owner.Flags.tdExplicitLayout
                 and not owner.Flags.tdSequentialLayout and table_name(owner.Extends)=="TypeRef"
                 and not any(x.Parent.row is owner for x in rows(tables,"ClassLayout")),
                 "progress_manager_wrong_object_layout")
            signed_mscorlib(md,owner.Extends.row,"System.Object")
            need(any(e.row is method for e in owner.MethodList) and str(method.Name)==".ctor"
                 and method.Rva>0 and blob(method.Signature)==b"\x20\x00\x01" and not method.Flags.mdStatic
                 and method.Flags.mdRTSpecialName and method.Flags.mdSpecialName,
                 "progress_manager_wrong_constructor")
            fs=[]
            for entry in owner.FieldList:
                row=entry.row
                fid=fids.get(id(row),0)
                need(fid>(fs[-1][0] if fs else 0) and not row.Flags.fdStatic
                     and not row.Flags.fdLiteral and not row.Flags.fdHasFieldRVA,
                     "progress_manager_wrong_original_field")
                fs.append((fid,str(row.Name),blob(row.Signature)))
            size, payload, lists=pack(rid,fs,verify_list,verify_scenes)
            sizes[f"0x{0x02000000+rid:08x}"]=size
            fields.update(payload)
            templates.update(lists)
        return {"object_sizes":sizes,"fields":fields,"closed_list_slots":templates}
    except ProgressManagerError:
        raise
    except Exception:
        raise ProgressManagerError("progress_manager_original_metadata_unavailable") from None
