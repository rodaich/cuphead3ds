"""Port-defined ARM32 payload for exact original PlayerData, not a save reader."""
import hashlib
import json
from pathlib import Path

try:
    from .cuphead_collision_layout import Metadata, blob, identity, rows, table_name, type_name
    from .cuphead_player_find_binding import checked_method
    from .cuphead_playerinput_layout import coded_index
    from .cuphead_playerdata_save_index_proof import body, token
except ImportError:
    from cuphead_collision_layout import Metadata, blob, identity, rows, table_name, type_name
    from cuphead_player_find_binding import checked_method
    from cuphead_playerinput_layout import coded_index
    from cuphead_playerdata_save_index_proof import body, token

GAME = "Assembly-CSharp.dll"
OWNER, PUZZLE_ORDER, PUZZLE_INIT = 0x0200040b, 0x040017cf, 0x06000e89
INT32 = 0x01000090
FIELD_DIGEST = "f7992da0842ff77f6202ca21d6f73ca67d26598e50e4c8db8d0d264e6ba78fc5"
ENUMS = {0x24cc:"Zone",0x0f80:"Filter"}
LIST_SIG = bytes.fromhex("061512050111a4cc")
BASE_KEY, SLOT_KEY = f"0x{OWNER:08x}", f"0x{PUZZLE_ORDER:08x}"


class PlayerDataLayoutError(ValueError):
    """Fixed reason string suitable for private proof runners."""


def need(ok,reason):
    if not ok:
        raise PlayerDataLayoutError(reason)


def at(rows_, rid):
    need(0<rid<=len(rows_),"playerdata_layout_type_reference_missing")
    return rows_[rid-1]


def signed_mscorlib(md, ref, target):
    expected_type={
        "System.Object":"playerdata_layout_wrong_object_type",
        "System.Enum":"playerdata_layout_wrong_enum_base_type",
        "System.Int32":"playerdata_layout_wrong_int32_type",
        "System.Collections.Generic.List`1":"playerdata_layout_wrong_list_type",
    }.get(target)
    scope=ref.ResolutionScope
    need(expected_type is not None and type_name(ref)==target and table_name(scope)=="AssemblyRef",
         expected_type or "playerdata_layout_unknown_clr_type")
    signature=identity(scope.row)
    need(signature[0]=="mscorlib" and signature[-1]==bytes.fromhex("b77a5c561934e089"),
         "playerdata_layout_wrong_clr_scope")
    linked=md.directory/"mscorlib.dll"
    need(linked.is_file() and not linked.is_symlink(),"playerdata_layout_linked_clr_missing")
    mt=md.load(linked).net.mdtables
    asm=rows(mt,"Assembly")
    definitions=[r for r in rows(mt,"TypeDef") if type_name(r)==target]
    need(len(asm)==1 and identity(asm[0])==signature and len(definitions)==1,
         "playerdata_layout_wrong_linked_clr_type")
    return definitions[0],mt


def decode_zone_list(sig):
    """Decode FIELD GENERICINST CLASS List`1 <VALUETYPE Zone> from original bytes."""
    need(sig[:3]==b"\x06\x15\x12","playerdata_layout_wrong_list_signature")
    list_coded,next_pos=coded_index(sig,3)
    count,argument=coded_index(sig,next_pos)
    need((list_coded&3)==1 and (list_coded>>2)>0 and count==1 and
         sig[argument:argument+1]==b"\x11","playerdata_layout_wrong_list_signature")
    enum_coded,end=coded_index(sig,argument+1)
    need(enum_coded==0x24cc and end==len(sig),"playerdata_layout_wrong_list_argument")
    return list_coded>>2,enum_coded


def layout_rows(field_records, class_ref, enum_i4, closed_list, *, expected_digest=FIELD_DIGEST):
    """Lay out every authenticated field in raw metadata order, no selective offsets."""
    records=list(field_records)
    data=json.dumps([(t,n,s.hex(),f) for t,n,s,f in records],separators=(",",":"),
                    ensure_ascii=True).encode()
    need(hashlib.sha256(data).hexdigest()==expected_digest,"playerdata_layout_original_field_order_changed")
    fields,refs={},{}
    offset=0
    for field,name,raw,static in records:
        if static:
            continue
        shape,target=None,None
        if raw==b"\x06\x02":
            width=1
        else:
            width=4
            if raw==b"\x06\x08":
                pass
            elif raw==b"\x06\x0e":
                shape="string"
            elif raw==b"\x06\x1d\x08":
                shape,target="int32_szarray",f"0x{INT32:08x}"
            elif raw==LIST_SIG:
                closed_list(*decode_zone_list(raw))
                shape,target="list_enum_i4",None
            elif raw[:2] in (b"\x06\x11",b"\x06\x12"):
                coded,end=coded_index(raw,2)
                need(end==len(raw),"playerdata_layout_wrong_coded_index")
                if raw[1]==0x11:
                    enum_i4(coded)
                else:
                    shape,target="class",class_ref(coded)
            else:
                raise PlayerDataLayoutError("playerdata_layout_unsupported_field")
        offset=(offset+width-1)&-width
        need(field not in fields,"playerdata_layout_duplicate_field")
        fields[field]={"owner":"PlayerData","owner_token":BASE_KEY,"symbol":"PlayerData::"+name,
                       "signature_hex":raw.hex(),"offset":offset}
        if shape is not None:
            refs[field]={"shape":shape,"raw_type_token":target,"width":width}
        offset+=width
    size=(offset+3)&-4
    for field in fields.values():
        field["object_size"]=size
    return {"fields":fields,"object_sizes":{BASE_KEY:size},"inherited_prefixes":{},"reference_slot_shapes":refs}


def prove_playerdata_layout(md,tables,game):
    try:
        need(tables is md.game.net.mdtables,"playerdata_layout_wrong_module")
        asm=rows(tables,"Assembly")
        types=rows(tables,"TypeDef")
        typerefs=rows(tables,"TypeRef")
        need(len(asm)==1 and str(asm[0].Name)=="Assembly-CSharp","playerdata_layout_wrong_module")
        cls=at(types,OWNER&0xffffff)
        fl=cls.Flags
        need(type_name(cls)=="PlayerData" and fl.tdAutoLayout and not fl.tdExplicitLayout
             and not fl.tdSequentialLayout and table_name(cls.Extends)=="TypeRef"
             and not any(x.Parent.row is cls for x in rows(tables,"ClassLayout")),
             "playerdata_layout_wrong_root_storage")
        signed_mscorlib(md,cls.Extends.row,"System.Object")
        ids={id(f):i for i,f in enumerate(rows(tables,"Field"),1)}
        records=[]
        previous=0
        for entry in cls.FieldList:
            fld=entry.row
            rid=ids.get(id(fld),0)
            flags=fld.Flags
            need(rid>previous and (flags.fdStatic or not flags.fdHasFieldRVA and not flags.fdLiteral),
                 "playerdata_layout_invalid_declared_field")
            previous=rid
            records.append((f"0x{0x04000000+rid:08x}",str(fld.Name),blob(fld.Signature),bool(flags.fdStatic)))

        references={}
        def class_ref(coded):
            need(coded&3==0,"playerdata_layout_wrong_class_reference")
            rid=coded>>2
            target=at(types,rid)
            base=target.Extends
            need(getattr(base,"row",None) is not None and type_name(base.row) not in ("System.ValueType","System.Enum"),
                 "playerdata_layout_wrong_class_reference")
            tok=f"0x{0x02000000+rid:08x}"
            references[tok]=type_name(target)
            return tok

        def enum_i4(coded):
            need(coded in ENUMS,"playerdata_layout_unverified_enum")
            target=at(types,coded>>2)
            need(type_name(target)==ENUMS[coded] and table_name(target.Extends)=="TypeRef",
                 "playerdata_layout_wrong_enum")
            signed_mscorlib(md,target.Extends.row,"System.Enum")
            vals=[e.row for e in target.FieldList if not e.row.Flags.fdStatic]
            need(len(vals)==1 and str(vals[0].Name)=="value__" and blob(vals[0].Signature)==b"\x06\x08"
                 and vals[0].Flags.fdRTSpecialName and vals[0].Flags.fdSpecialName
                 and not vals[0].Flags.fdHasFieldRVA and not vals[0].Flags.fdLiteral,
                 "playerdata_layout_wrong_enum_storage")

        def closed_list(rid, enum_coded):
            ref=at(typerefs,rid)
            definition,linked=signed_mscorlib(md,ref,"System.Collections.Generic.List`1")
            need(sum(table_name(row.Owner)=="TypeDef" and row.Owner.row is definition and row.Number==0
                     for row in rows(linked,"GenericParam"))==1,
                 "playerdata_layout_wrong_generic_reference")
            enum_i4(enum_coded)

        out=layout_rows(records,class_ref,enum_i4,closed_list)
        span=out["fields"].get(SLOT_KEY,{})
        need(span.get("signature_hex")=="061d08" and span.get("symbol")=="PlayerData::curseCharmPuzzleOrder"
             and span.get("offset")==16 and span.get("object_size")==104
             and out["reference_slot_shapes"].get(SLOT_KEY)=={
                 "shape":"int32_szarray","raw_type_token":f"0x{INT32:08x}","width":4},
             "playerdata_layout_wrong_puzzle_field_span")
        element=at(typerefs,INT32&0xffffff)
        signed_mscorlib(md,element,"System.Int32")
        method=checked_method(tables,OWNER,PUZZLE_INIT,"PlayerData","CreateCursePuzzleVariables","200001",False)
        inst=body(md.game,game[PUZZLE_INIT],method,GAME,"CreateCursePuzzleVariables","200001","0704151205010815120501080808")
        need(len(inst)>48 and [i.opcode.name for i in inst[30:34]]==["ldarg.0","ldc.i4.3","newarr","stfld"]
             and token(inst[32])==INT32 and token(inst[33])==PUZZLE_ORDER and inst[48].opcode.name=="stelem.i4",
             "playerdata_layout_original_int32_array_binding_changed")
        out.update(assembly=GAME,abi="cuphead-arm32-playerdata-v1",
                   assembly_sha256=hashlib.sha256(bytes(md.game.__data__)).hexdigest(),ref_types=references,
                   original_playerdata_layout_verified=True,covers_save_loading=False,
                   puzzle_array={"field":PUZZLE_ORDER,"element_type":INT32,"element_width":4,
                                 "element_has_refs":False,"alloc_site":int(inst[32].offset),
                                 "store_site":int(inst[33].offset)})
        return out
    except PlayerDataLayoutError:
        raise
    except Exception:
        raise PlayerDataLayoutError("playerdata_layout_original_metadata_unavailable") from None


def prove_playerdata_puzzle_layout(md,tables,game):
    """Expose the exact proven puzzle field ABI to the caller-scoped backend."""
    return puzzle_layout_receipt(prove_playerdata_layout(md,tables,game))


def puzzle_layout_receipt(layout):
    need(layout.get("original_playerdata_layout_verified") is True,"playerdata_layout_unverified_receipt")
    slot=layout["fields"][SLOT_KEY]
    return {"playerdata_puzzle_layout_verified":True,"owner":OWNER,"field":PUZZLE_ORDER,
            "offset":slot["offset"],"payload_bytes":slot["object_size"],
            "int32_array_stride":layout["puzzle_array"]["element_width"]}
