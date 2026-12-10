"""Port-defined ARM32 arena layout for the exact original PlayerInput closure.

Unity's external MonoBehaviour state lives in the native registry, not this
payload. This is not a measurement of any desktop Mono/Unity object offsets.
"""
import hashlib
from pathlib import Path
import re

try:
    from .cuphead_collision_layout import Metadata, blob, identity, one, rows, table_name, type_name
except ImportError:
    from cuphead_collision_layout import Metadata, blob, identity, one, rows, table_name, type_name

ASSEMBLY = "Assembly-CSharp.dll"
BASE = "0x0200035c"
PLAYER = "0x02000ac9"
CAMERA = "0x040048bb"
TRANSFORM = "0x01000003"
# TypeDefOrRef coded indices, not metadata token RIDs.
INLINE_ENUMS = {
    0x0fc4: "Layer",
    0x2b20: "PlayerId",
}
ABI = "cuphead-arm32-playerinput-v1"


class PlayerInputLayoutError(ValueError):
    """Fixed diagnostic labels only."""


def need(ok, reason):
    if not ok:
        raise PlayerInputLayoutError(reason)


def coded_index(raw, start):
    need(start < len(raw), "player_layout_truncated_type_index")
    byte = raw[start]
    if byte < 0x80:
        return byte, start+1
    width = 2 if byte < 0xc0 else 4 if byte < 0xe0 else 0
    need(width and start+width <= len(raw), "player_layout_invalid_type_index")
    value = byte & (0x3f if width == 2 else 0x1f)
    for b in raw[start+1:start+width]:
        value = (value<<8)|b
    need(value >= (0x80 if width == 2 else 0x4000), "player_layout_noncanonical_type_index")
    return value,start+width


def field_shape(sig, resolve_class, prove_enum_i4=None):
    """Return raw (width, alignment, direct ref token or None, reference shape)."""
    need(isinstance(sig,bytes) and 2 <= len(sig) <= 32 and sig[0]==6, "player_layout_invalid_field_signature")
    scalars = {2:1,4:1,5:1,3:2,6:2,7:2,8:4,9:4,12:4}

    def element(pos, nesting):
        need(pos < len(sig) and nesting < 8, "player_layout_invalid_field_element")
        kind = sig[pos]
        if kind in scalars:
            width = scalars[kind]
            return (width,width,None,None),pos+1
        if kind in (0x0e,0x1c):
            return (4,4,None,"string" if kind==0x0e else "object"),pos+1
        if kind==0x12:
            coded,end=coded_index(sig,pos+1)
            need(coded>>2 and coded&3 in (0,1), "player_layout_invalid_class_token")
            return (4,4,resolve_class(coded),"class"),end
        if kind==0x1d:
            _,end=element(pos+1,nesting+1)
            return (4,4,None,"szarray"),end
        if kind==0x11 and prove_enum_i4 is not None:
            coded,end=coded_index(sig,pos+1)
            need(coded in INLINE_ENUMS,"player_layout_unverified_inline_enum")
            prove_enum_i4(coded)
            return (4,4,None,None),end
        # Includes I8/R8, other VALUETYPEs, GenericInst, mappings with modifiers
        # and native pointers: none gets a guessed scalar/reference span.
        raise PlayerInputLayoutError("player_layout_unsupported_instance_field_shape")

    shape,end=element(1,0)
    need(end==len(sig),"player_layout_trailing_signature")
    return shape


def allocate_prefixes(chain, resolve_class, prove_enum_i4=None):
    """Resolve all fields before returning any field map."""
    offset=0
    layouts,sizes,prefixes,references={}, {}, {}, {}
    previous=None
    for token,name,raw_fields in chain:
        need(token not in sizes, "player_layout_duplicate_owner")
        if previous is not None:
            prefixes[token]=previous
        own=[]
        for member, field_name, sig in raw_fields:
            need(member not in layouts and all(x[0]!=member for x in own),"player_layout_duplicate_field")
            size,alignment,ref,kind=field_shape(sig,resolve_class,prove_enum_i4)
            offset=(offset+alignment-1)&-alignment
            own.append((member,field_name,sig,offset,size,ref,kind))
            offset+=size
            need(offset<=65532,"player_layout_capacity")
        offset=(offset+3)&-4
        sizes[token]=offset
        for member,field,sig,off,width,ref,kind in own:
            layouts[member]={"owner":name,"owner_token":token,"symbol":name+"::"+field,
                             "signature_hex":sig.hex(),"offset":off,"object_size":offset}
            if kind is not None:
                references[member]={"shape":kind,"raw_type_token":ref,"width":width}
        previous=token
    return {"fields":layouts,"object_sizes":sizes,"inherited_prefixes":prefixes,
            "reference_slot_shapes":references}


def prove_local_enum_i4(md, types, coded):
    """Authenticate the exact local enum and signed Int32 backing shape."""
    need(coded in INLINE_ENUMS and 0<coded>>2<=len(types), "player_layout_unverified_inline_enum")
    row=types[(coded>>2)-1]
    need(type_name(row)==INLINE_ENUMS[coded],"player_layout_wrong_inline_enum")
    base=row.Extends
    need(table_name(base)=="TypeRef" and type_name(base.row)=="System.Enum",
         "player_layout_wrong_inline_enum_base")
    scope=base.row.ResolutionScope
    need(table_name(scope)=="AssemblyRef","player_layout_wrong_inline_enum_scope")
    source=identity(scope.row)
    need(source[0]=="mscorlib" and source[-1]==bytes.fromhex("b77a5c561934e089"),
         "player_layout_wrong_inline_enum_scope")
    dll=md.directory/"mscorlib.dll"
    need(dll.is_file() and not dll.is_symlink(),"player_layout_reference_assembly_missing")
    clr=md.load(dll).net.mdtables
    assemblies=rows(clr,"Assembly")
    need(len(assemblies)==1 and identity(assemblies[0])==source
         and sum(type_name(td)=="System.Enum" for td in rows(clr,"TypeDef"))==1,
         "player_layout_wrong_inline_enum_scope")
    instance=[edge.row for edge in row.FieldList if not edge.row.Flags.fdStatic]
    need(len(instance)==1,"player_layout_wrong_inline_enum_storage")
    value=instance[0]
    need(str(value.Name)=="value__" and blob(value.Signature)==b"\x06\x08"
         and value.Flags.fdRTSpecialName and value.Flags.fdSpecialName
         and not value.Flags.fdHasFieldRVA and not value.Flags.fdLiteral,
         "player_layout_wrong_inline_enum_storage")


def playerinput_layout_from_metadata(md, assembly_sha256):
    need(type(assembly_sha256) is str and re.fullmatch(r"[a-f0-9]{64}",assembly_sha256)
         and hashlib.sha256(bytes(md.game.__data__)).hexdigest()==assembly_sha256,
         "player_layout_original_fingerprint_mismatch")
    tables=md.game.net.mdtables
    own_asm=rows(tables,"Assembly")
    types=rows(tables,"TypeDef")
    fields=rows(tables,"Field")
    typerefs=rows(tables,"TypeRef")
    need(len(own_asm)==1 and str(own_asm[0].Name)=="Assembly-CSharp", "player_layout_wrong_assembly")
    field_ids={id(row):f"0x{0x04000000+i:08x}" for i,row in enumerate(fields,1)}
    need(len(field_ids)==len(fields), "player_layout_duplicate_raw_field")

    def finish_type(row):
        base=getattr(row,"Extends",None)
        # Reject value/enumeration types misdeclared as a class signature.
        if getattr(base,"row",None) is not None:
            need(type_name(base.row) not in ("System.ValueType","System.Enum"),"player_layout_class_is_value")

    external_types={}
    ref_types={}

    def resolve_class(coded):
        index, tag=coded>>2,coded&3
        if tag==0:
            need(0<index<=len(types),"player_layout_missing_class_definition")
            row=types[index-1]
            token=f"0x{0x02000000+index:08x}"
            finish_type(row)
            ref_types[token]=type_name(row)
            return token
        need(tag==1 and 0<index<=len(typerefs),"player_layout_missing_class_reference")
        ref=typerefs[index-1]
        scope=ref.ResolutionScope
        need(table_name(scope)=="AssemblyRef","player_layout_unsupported_reference_scope")
        module=str(scope.row.Name)
        need(re.fullmatch(r"[A-Za-z0-9_.]+",module) and ".." not in module,
             "player_layout_unsafe_reference_scope")
        dll=md.directory/(module+".dll")
        need(dll.is_file() and not dll.is_symlink(),"player_layout_reference_assembly_missing")
        scoped=md.load(dll).net.mdtables
        need(identity(one(rows(scoped,"Assembly"),"player_layout_bad_reference_assembly"))==identity(scope.row),
             "player_layout_reference_scope_mismatch")
        name=type_name(ref)
        target=one((t for t in rows(scoped,"TypeDef") if type_name(t)==name),
                   "player_layout_reference_definition_missing")
        finish_type(target)
        token=f"0x{0x01000000+index:08x}"
        external_types[token]=name
        ref_types[token]=name
        return token

    chain=[]
    flags=("tdAutoLayout","tdSequentialLayout","tdExplicitLayout")
    for token,name in ((BASE,"AbstractMonoBehaviour"),(PLAYER,"PlayerInput")):
        index=int(token,16)&0xffffff
        need(0<index<=len(types) and type_name(types[index-1])==name, "player_layout_wrong_declaring_type")
        td=types[index-1]
        need([f for f in flags if getattr(td.Flags,f,False)]==["tdAutoLayout"],"player_layout_unexpected_class_layout")
        base=td.Extends
        if token==BASE:
            need(table_name(base)=="TypeRef" and type_name(base.row)=="UnityEngine.MonoBehaviour"
                 and table_name(base.row.ResolutionScope)=="AssemblyRef"
                 and str(base.row.ResolutionScope.row.Name)=="UnityEngine.CoreModule",
                 "player_layout_wrong_engine_root")
            rid=next((i for i,x in enumerate(typerefs,1) if x is base.row),None)
            need(rid is not None,"player_layout_wrong_engine_root")
            resolve_class((rid<<2)|1)
        else:
            need(table_name(base)=="TypeDef" and base.row is types[(int(BASE,16)&0xffffff)-1],
                 "player_layout_wrong_game_inheritance")
        data=[]
        previous=0
        for e in td.FieldList:
            fd=e.row
            member=field_ids.get(id(fd))
            need(member and int(member,16)>previous,"player_layout_invalid_field_order")
            previous=int(member,16)
            if fd.Flags.fdStatic:
                continue
            need(not any(getattr(fd.Flags,k,False) for k in ("fdLiteral","fdHasFieldRVA")),
                 "player_layout_unexpected_instance_field_flags")
            data.append((member,str(fd.Name),blob(fd.Signature)))
        chain.append((token,name,data))
        ref_types[token]=name
    out=allocate_prefixes(chain,resolve_class,lambda coded: prove_local_enum_i4(md,types,coded))
    camera=out["fields"].get(CAMERA,{})
    need(camera.get("symbol")=="PlayerInput::cameraTransform" and camera.get("signature_hex")=="06120d"
         and external_types.get(TRANSFORM)=="UnityEngine.Transform","player_layout_camera_field_changed")
    out.update(assembly=ASSEMBLY,assembly_sha256=assembly_sha256,external_types=external_types,
               ref_types=ref_types,abi=ABI,engine_root_payload_prefix=0,
               covers_runtime_instantiation=False)
    return out


def private_playerinput_layout(game_dll, assembly_sha256):
    game=Path(game_dll)
    need(game.name==ASSEMBLY and game.is_file() and not game.is_symlink(),"player_layout_unsafe_game_assembly")
    md=None
    try:
        md=Metadata(game)
        return playerinput_layout_from_metadata(md,assembly_sha256)
    except PlayerInputLayoutError:
        raise
    except Exception:
        raise PlayerInputLayoutError("player_layout_original_metadata_unavailable") from None
    finally:
        if md is not None:
            md.close()
