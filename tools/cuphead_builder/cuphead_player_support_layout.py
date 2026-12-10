"""Raw-linked ARM32 arena layouts for the original stats and camera controllers.

A proved delegate or authored reference remains a managed slot. This does
not initialize the live camera, fabricate a loadout, or run player methods.
"""
import hashlib
from pathlib import Path
import re

try:
    from . import cuphead_player_motor_layout as motor
    from .cuphead_collision_layout import Metadata, blob, identity, one, rows, table_name, type_name
    from .cuphead_playerinput_layout import field_shape
except ImportError:
    import cuphead_player_motor_layout as motor
    from cuphead_collision_layout import Metadata, blob, identity, one, rows, table_name, type_name
    from cuphead_playerinput_layout import field_shape

GAME = "Assembly-CSharp.dll"
PARENT = "0x020009d1"
STATS = "0x02000ad3"
CAMERA = "0x02000ac3"
CONFIG = {
    STATS: ("PlayerStatsManager",{
        "<State>k__BackingField": (bytes.fromhex("0611ab58"),"player_state"),
        "lastMoveDir": (bytes.fromhex("06118e00"),"Trilean2"),
        "currentMoveDir": (bytes.fromhex("06118e00"),"Trilean2"),
    }),
    CAMERA: ("PlayerCameraController",{
        "rect": (bytes.fromhex("061180fd"),"UnityEngine.Rect"),
    }),
}


class PlayerSupportLayoutError(ValueError):
    """Fixed diagnostic labels; does not disclose paths or extracted values."""


def need(ok,reason):
    if not ok:
        raise PlayerSupportLayoutError(reason)


def append_fields(result,which,members,resolve_class,shape):
    """Append verifier-supplied known slots to an already proved parent prefix."""
    owner_name,special=CONFIG[which]
    end=result["object_sizes"][PARENT]
    seen=set()
    fields={}
    refs={}
    for token,name,sig in members:
        need(token not in result["fields"] and token not in fields,
             "player_support_layout_duplicate_field")
        if name in special:
            expected,shape_name=special[name]
            need(sig==expected and name not in seen,"player_support_layout_changed_special_field")
            seen.add(name)
            width,alignment,target,kind=shape(shape_name)
        else:
            width,alignment,target,kind=field_shape(sig,resolve_class)
        end=(end+alignment-1)&-alignment
        fields[token]=dict(owner=owner_name,owner_token=which,symbol=owner_name+"::"+name,
                           offset=end,signature_hex=sig.hex())
        if kind is not None:
            refs[token]=dict(shape=kind,raw_type_token=target,width=width)
        end+=width
        need(end<=65532,"player_support_layout_capacity")
    need(seen==set(special),"player_support_layout_missing_special_field")
    total=(end+3)&-4
    for field in fields.values():
        field["object_size"]=total
    result["fields"].update(fields)
    result["reference_slot_shapes"].update(refs)
    result["inherited_prefixes"][which]=PARENT
    result["object_sizes"][which]=total
    return total


def layout_from_metadata(md,digest,which):
    need(which in CONFIG,"player_support_layout_unknown_owner")
    owner_name,_=CONFIG[which]
    need(type(digest) is str and re.fullmatch(r"[a-f0-9]{64}",digest)
         and hashlib.sha256(bytes(md.game.__data__)).hexdigest()==digest,"player_support_layout_digest")
    # Reuse the original motor proof of *only* the shared inherited prefix.
    # Parent offsets stay identical for both siblings in the port's ABI.
    inherited=motor.layout_from_metadata(md,digest)
    keep={f"0x{0x02000000+rid:08x}" for rid,_ in motor.CHAIN[:-2]}
    fields={k:v for k,v in inherited["fields"].items() if v["owner_token"] in keep}
    result=dict(fields=fields,object_sizes={k:v for k,v in inherited["object_sizes"].items() if k in keep},
                inherited_prefixes={k:v for k,v in inherited["inherited_prefixes"].items() if k in keep},
                reference_slot_shapes={k:v for k,v in inherited["reference_slot_shapes"].items() if k in fields})
    tables=md.game.net.mdtables
    types,refs,raw_fields=(rows(tables,k) for k in ("TypeDef","TypeRef","Field"))
    row=motor.metadata_index(types,int(which,16)&0xffffff,"player_support_layout_owner_missing")
    base=motor.metadata_index(types,0x9d1,"player_support_layout_base_missing")
    need(type_name(row)==owner_name and type_name(base)=="AbstractPlayerComponent"
         and row.Flags.tdAutoLayout and not row.Flags.tdExplicitLayout and not row.Flags.tdSequentialLayout
         and table_name(row.Extends)=="TypeDef" and row.Extends.row is base,"player_support_layout_hierarchy")
    ref_types=dict(inherited["ref_types"])
    external_types=dict(inherited["external_types"])
    ref_types[which]=owner_name

    def resolve(coded):
        rid,tag=coded>>2,coded&3
        need(tag in (0,1),"player_support_layout_bad_reference")
        target=motor.metadata_index(types if tag==0 else refs,rid,"player_support_layout_bad_reference")
        name=type_name(target)
        token=f"0x{(0x02000000 if tag==0 else 0x01000000)+rid:08x}"
        if tag:
            scope=target.ResolutionScope
            need(table_name(scope)=="AssemblyRef","player_support_layout_bad_reference_scope")
            expected=identity(scope.row)
            need(re.fullmatch(r"[A-Za-z0-9_.]+",expected[0]) and ".." not in expected[0],
                 "player_support_layout_bad_reference_scope")
            path=md.directory/(expected[0]+".dll")
            need(path.is_file() and not path.is_symlink(),"player_support_layout_reference_missing")
            net=md.load(path).net.mdtables
            need(identity(one(rows(net,"Assembly"),"player_support_layout_reference_scope"))==expected,
                 "player_support_layout_reference_scope")
            target=one((t for t in rows(net,"TypeDef") if type_name(t)==name),
                       "player_support_layout_reference_definition")
            external_types[token]=name
        parent=getattr(getattr(target,"Extends",None),"row",None)
        need(parent is None or type_name(parent) not in ("System.Enum","System.ValueType"),
             "player_support_layout_wrong_reference_kind")
        ref_types[token]=name
        return token

    aggregate_sizes={}

    def shape(shape_name):
        if shape_name=="Trilean2":
            if shape_name not in aggregate_sizes:
                aggregate_sizes[shape_name]=motor.verify_motor_value(md,tables,types,refs,shape_name)
            return aggregate_sizes[shape_name]
        if shape_name=="UnityEngine.Rect":
            ref=motor.metadata_index(refs,0x3f,"player_support_layout_rect_missing")
            engine,rect,module=md.resolve_ref(tables,ref)
            need(module=="UnityEngine.CoreModule" and type_name(rect)==shape_name,
                 "player_support_layout_rect_identity")
            motor.prove_signed_base(md,rect,"ValueType")
            motor.verify_sequential(engine,rect,16)
            motor.exact_storage(rect,("m_XMin","m_YMin","m_Width","m_Height"),(b"\x06\x0c",)*4)
            need(md.value_layout(engine,rect)[:3]==(16,4,()),"player_support_layout_rect_size")
            aggregate_sizes[shape_name]=(16,4,None,None)
            return aggregate_sizes[shape_name]
        need(shape_name=="player_state","player_support_layout_unknown_shape")
        enum=motor.metadata_index(types,0xad6,"player_support_layout_enum_missing")
        need(type_name(enum)=="PlayerState" and
             [n.EnclosingClass.row for n in rows(tables,"NestedClass") if n.NestedClass.row is enum]==[row],
             "player_support_layout_enum_identity")
        motor.prove_signed_base(md,enum,"Enum")
        value=motor.exact_storage(enum,("value__",),(b"\x06\x08",))[0]
        need(value.Flags.fdRTSpecialName and value.Flags.fdSpecialName,"player_support_layout_enum_storage")
        return 4,4,None,None

    ids={id(f):i for i,f in enumerate(raw_fields,1)}
    last=0
    members=[]
    for entry in row.FieldList:
        field=entry.row
        rid=ids.get(id(field),0)
        need(rid>last,"player_support_layout_field_order")
        last=rid
        if field.Flags.fdStatic:
            continue
        need(not field.Flags.fdLiteral and not field.Flags.fdHasFieldRVA,"player_support_layout_field_flags")
        members.append((f"0x{0x04000000+rid:08x}",str(field.Name),blob(field.Signature)))
    size=append_fields(result,which,members,resolve,shape)
    component={"assembly":GAME,"assembly_sha256":digest,"abi":"cuphead-arm32-source-component-v1",
               "namespace":"","class":owner_name,"typedef_token":int(which,16),
               "instance_payload_bytes":size,"inherits_verified_engine_monobehaviour":True}
    result.update(assembly=GAME,assembly_sha256=digest,external_types=external_types,ref_types=ref_types,
                  engine_root_payload_prefix=0,authoritative_component=component,
                  covers_runtime_instantiation=False)
    return result


def private_player_support_layout(path,digest,which):
    path=Path(path)
    need(path.name==GAME and path.is_file() and not path.is_symlink(),"player_support_layout_unsafe_input")
    md=None
    try:
        md=Metadata(path)
        return layout_from_metadata(md,digest,which)
    except PlayerSupportLayoutError:
        raise
    except Exception:
        raise PlayerSupportLayoutError("player_support_layout_original_metadata_unavailable") from None
    finally:
        if md is not None:
            md.close()
