"""Digest-scoped ARM32 payload for the original on-foot controller hierarchy.

Unity engine state is external. This proves allocation spans and field identities,
not serialized values, executable lifecycle, or the Linux/Windows Mono layout.
"""
import hashlib
from pathlib import Path
import re

try:
    from .cuphead_collision_layout import Metadata, blob, identity, one, rows, table_name, type_name
    from .cuphead_playerinput_layout import coded_index, field_shape, prove_local_enum_i4
except ImportError:
    from cuphead_collision_layout import Metadata, blob, identity, one, rows, table_name, type_name
    from cuphead_playerinput_layout import coded_index, field_shape, prove_local_enum_i4

GAME = "Assembly-CSharp.dll"
CHAIN = ((0x35c, "AbstractMonoBehaviour"), (0x9c8, "AbstractPausableComponent"),
         (0x9d2, "AbstractPlayerController"), (0xa1d, "LevelPlayerController"))
PLAYER_MODE = 0x2b40

class ControllerLayoutError(ValueError):
    """A fixed safe reason string, without private metadata or file paths."""


def need(condition, reason):
    if not condition:
        raise ControllerLayoutError(reason)


def metadata_index(items, rid, reason):
    need(type(rid) is int and 0 < rid <= len(items), reason)
    return items[rid-1]


def assemble(chain, resolve_reference, prove_enum):
    """Build the same ARM32 prefix-aligned ABI used by PlayerInput."""
    fields, sizes, prefixes, refs = {}, {}, {}, {}
    offset = 0
    parent = None
    for token, name, members in chain:
        need(token not in sizes, "controller_layout_duplicate_type")
        if parent is not None:
            prefixes[token] = parent
        allocated = []
        for member, label, sig in members:
            need(member not in fields and all(r[0]!=member for r in allocated),
                 "controller_layout_duplicate_field")
            if sig[:2] == b"\x06\x11" and coded_index(sig,2) == (PLAYER_MODE,len(sig)):
                prove_enum(PLAYER_MODE)
                size, alignment, target, kind = 4,4,None,None
            else:
                size, alignment, target, kind = field_shape(sig, resolve_reference, prove_enum)
            offset = (offset+alignment-1)&-alignment
            allocated.append((member,label,sig,offset,size,target,kind))
            offset += size
            need(offset <= 65532, "controller_layout_capacity")
        offset = (offset+3)&-4
        sizes[token] = offset
        for member,label,sig,off,size,target,kind in allocated:
            fields[member] = dict(owner=name,owner_token=token,symbol=name+"::"+label,
                                  signature_hex=sig.hex(),offset=off,object_size=offset)
            if kind is not None:
                refs[member] = dict(shape=kind,raw_type_token=target,width=size)
        parent = token
    return dict(fields=fields,object_sizes=sizes,inherited_prefixes=prefixes,reference_slot_shapes=refs)


def prove_mode_enum(md, types):
    enum = metadata_index(types,PLAYER_MODE>>2,"controller_layout_mode_missing")
    base = enum.Extends
    need(type_name(enum)=="PlayerMode" and table_name(base)=="TypeRef"
         and type_name(base.row)=="System.Enum", "controller_layout_mode_identity")
    scope = base.row.ResolutionScope
    need(table_name(scope)=="AssemblyRef","controller_layout_mode_scope")
    expected = identity(scope.row)
    need(expected[0]=="mscorlib" and expected[-1]==bytes.fromhex("b77a5c561934e089"),
         "controller_layout_mode_scope")
    path = md.directory/"mscorlib.dll"
    need(path.is_file() and not path.is_symlink(),"controller_layout_mode_scope")
    tables = md.load(path).net.mdtables
    need(identity(one(rows(tables,"Assembly"),"controller_layout_mode_scope"))==expected
         and sum(type_name(t)=="System.Enum" for t in rows(tables,"TypeDef"))==1,
         "controller_layout_mode_scope")
    storage=[edge.row for edge in enum.FieldList if not edge.row.Flags.fdStatic]
    need(len(storage)==1,"controller_layout_mode_storage")
    value=storage[0]
    need(str(value.Name)=="value__" and blob(value.Signature)==b"\x06\x08"
         and value.Flags.fdRTSpecialName and value.Flags.fdSpecialName
         and not value.Flags.fdHasFieldRVA and not value.Flags.fdLiteral,
         "controller_layout_mode_storage")


def layout_from_metadata(md, digest):
    need(type(digest) is str and re.fullmatch(r"[a-f0-9]{64}",digest)
         and hashlib.sha256(bytes(md.game.__data__)).hexdigest()==digest,
         "controller_layout_digest")
    tables=md.game.net.mdtables
    asm, types, typerefs, fields=(rows(tables,k) for k in ("Assembly","TypeDef","TypeRef","Field"))
    need(len(asm)==1 and str(asm[0].Name)=="Assembly-CSharp","controller_layout_scope")
    field_ids={id(row):i for i,row in enumerate(fields,1)}
    ref_types, external_types, enum_cache = {}, {}, set()

    def resolve(coded):
        rid,tag=coded>>2,coded&3
        need(tag in (0,1),"controller_layout_bad_reference")
        row=metadata_index(types if tag==0 else typerefs,rid,"controller_layout_bad_reference")
        name=type_name(row)
        token=f"0x{(0x02000000 if tag==0 else 0x01000000)+rid:08x}"
        if tag:
            scope=row.ResolutionScope
            need(table_name(scope)=="AssemblyRef","controller_layout_bad_reference_scope")
            expected=identity(scope.row)
            need(re.fullmatch(r"[A-Za-z0-9_.]+",expected[0]) and ".." not in expected[0],
                 "controller_layout_bad_reference_scope")
            path=md.directory/(expected[0]+".dll")
            need(path.is_file() and not path.is_symlink(),"controller_layout_reference_missing")
            external=md.load(path).net.mdtables
            need(identity(one(rows(external,"Assembly"),"controller_layout_reference_scope"))==expected,
                 "controller_layout_reference_scope")
            row=one((t for t in rows(external,"TypeDef") if type_name(t)==name),
                    "controller_layout_reference_definition")
            external_types[token]=name
        base=getattr(getattr(row,"Extends",None),"row",None)
        need(base is None or type_name(base) not in ("System.Enum","System.ValueType"),
             "controller_layout_wrong_reference_kind")
        ref_types[token]=name
        return token

    def prove_enum(coded):
        if coded not in enum_cache:
            if coded==PLAYER_MODE:
                prove_mode_enum(md,types)
            else:
                prove_local_enum_i4(md,types,coded)
            enum_cache.add(coded)

    chain=[]
    previous=None
    for rid,name in CHAIN:
        row=metadata_index(types,rid,"controller_layout_missing_type")
        need(type_name(row)==name and row.Flags.tdAutoLayout and not row.Flags.tdExplicitLayout
             and not row.Flags.tdSequentialLayout,"controller_layout_type_identity")
        base=row.Extends
        if previous is None:
            need(table_name(base)=="TypeRef" and type_name(base.row)=="UnityEngine.MonoBehaviour"
                 and table_name(base.row.ResolutionScope)=="AssemblyRef"
                 and str(base.row.ResolutionScope.row.Name)=="UnityEngine.CoreModule",
                 "controller_layout_wrong_engine_root")
            root_rid=next((i for i,r in enumerate(typerefs,1) if r is base.row),0)
            resolve((root_rid<<2)|1)
        else:
            need(table_name(base)=="TypeDef" and base.row is previous,
                 "controller_layout_wrong_parent")
        token=f"0x{0x02000000+rid:08x}"
        ref_types[token]=name
        members=[]
        last=0
        for edge in row.FieldList:
            field=edge.row
            member=field_ids.get(id(field),0)
            need(member>last,"controller_layout_field_order")
            last=member
            if field.Flags.fdStatic:
                continue
            need(not field.Flags.fdLiteral and not field.Flags.fdHasFieldRVA,"controller_layout_field_flags")
            members.append((f"0x{0x04000000+member:08x}",str(field.Name),blob(field.Signature)))
        chain.append((token,name,members))
        previous=row
    result=assemble(chain,resolve,prove_enum)
    token="0x02000a1d"
    size=result["object_sizes"][token]
    need(0<size and len(result["fields"])>0,"controller_layout_empty")
    # Format consumed by the trusted native prefab binder. Only actual
    # raw-metadata-backed results reach this capability, never archive fixtures.
    component={"assembly":GAME,"assembly_sha256":digest,"abi":"cuphead-arm32-source-component-v1",
               "namespace":"","class":"LevelPlayerController","typedef_token":int(token,16),
               "instance_payload_bytes":size,"inherits_verified_engine_monobehaviour":True}
    result.update(assembly=GAME,assembly_sha256=digest,external_types=external_types,ref_types=ref_types,
                  engine_root_payload_prefix=0,authoritative_component=component,
                  covers_runtime_instantiation=False)
    return result


def private_player_controller_layout(path,digest):
    path=Path(path)
    need(path.name==GAME and path.is_file() and not path.is_symlink(),"controller_layout_unsafe_input")
    md=None
    try:
        md=Metadata(path)
        return layout_from_metadata(md,digest)
    except ControllerLayoutError:
        raise
    except Exception:
        raise ControllerLayoutError("controller_layout_original_metadata_unavailable") from None
    finally:
        if md is not None:
            md.close()
