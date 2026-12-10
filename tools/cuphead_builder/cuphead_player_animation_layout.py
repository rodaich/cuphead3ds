"""Raw-linked ARM32 arena layout for the original on-foot animation controller.

An authored array remains a managed slot: proving its element representation
does not allocate it or claim support for the renderer or Animator methods.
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
ANIMATION = "0x02000a11"
PARENT = "0x02000a0f"
NAME = "LevelPlayerAnimationController"
SPECIAL = {
    "lastTrueLookDir": (bytes.fromhex("06118e00"),"Trilean2"),
    "paladinShadowPosition": (bytes.fromhex("061d1121"),"UnityEngine.Vector3[]"),
    "paladinShadowScale": (bytes.fromhex("061d1121"),"UnityEngine.Vector3[]"),
}


class AnimationLayoutError(ValueError):
    """Fixed diagnostic labels; does not disclose paths or extracted values."""


def need(ok,reason):
    if not ok:
        raise AnimationLayoutError(reason)


def append_fields(result,members,resolve_class,shape):
    """Append verifier-supplied known slots to an already proved parent prefix."""
    end=result["object_sizes"][PARENT]
    seen=set()
    fields={}
    refs={}
    for token,name,sig in members:
        need(token not in result["fields"] and token not in fields,
             "animation_layout_duplicate_field")
        if name in SPECIAL:
            expected,shape_name=SPECIAL[name]
            need(sig==expected and name not in seen,"animation_layout_changed_special_field")
            seen.add(name)
            width,alignment,target,kind=shape(shape_name)
        else:
            width,alignment,target,kind=field_shape(sig,resolve_class)
        end=(end+alignment-1)&-alignment
        fields[token]=dict(owner=NAME,owner_token=ANIMATION,symbol=NAME+"::"+name,
                           offset=end,signature_hex=sig.hex())
        if kind is not None:
            refs[token]=dict(shape=kind,raw_type_token=target,width=width)
        end+=width
        need(end<=65532,"animation_layout_capacity")
    need(seen==set(SPECIAL),"animation_layout_missing_special_field")
    total=(end+3)&-4
    for field in fields.values():
        field["object_size"]=total
    result["fields"].update(fields)
    result["reference_slot_shapes"].update(refs)
    result["inherited_prefixes"][ANIMATION]=PARENT
    result["object_sizes"][ANIMATION]=total
    return total


def layout_from_metadata(md,digest):
    need(type(digest) is str and re.fullmatch(r"[a-f0-9]{64}",digest)
         and hashlib.sha256(bytes(md.game.__data__)).hexdigest()==digest,"animation_layout_digest")
    # Reuse the original motor proof of *only* the shared inherited prefix.
    # Parent offsets stay identical for both siblings in the port's ABI.
    inherited=motor.layout_from_metadata(md,digest)
    keep={f"0x{0x02000000+rid:08x}" for rid,_ in motor.CHAIN[:-1]}
    fields={k:v for k,v in inherited["fields"].items() if v["owner_token"] in keep}
    result=dict(fields=fields,object_sizes={k:v for k,v in inherited["object_sizes"].items() if k in keep},
                inherited_prefixes={k:v for k,v in inherited["inherited_prefixes"].items() if k in keep},
                reference_slot_shapes={k:v for k,v in inherited["reference_slot_shapes"].items() if k in fields})
    tables=md.game.net.mdtables
    types,refs,raw_fields=(rows(tables,k) for k in ("TypeDef","TypeRef","Field"))
    row,base=types[0xa11-1],types[0xa0f-1]
    need(type_name(row)==NAME and type_name(base)=="AbstractLevelPlayerComponent"
         and row.Flags.tdAutoLayout and not row.Flags.tdExplicitLayout and not row.Flags.tdSequentialLayout
         and table_name(row.Extends)=="TypeDef" and row.Extends.row is base,"animation_layout_hierarchy")
    ref_types=dict(inherited["ref_types"])
    external_types=dict(inherited["external_types"])
    ref_types[ANIMATION]=NAME

    def resolve(coded):
        rid,tag=coded>>2,coded&3
        need(tag in (0,1),"animation_layout_bad_reference")
        target=motor.metadata_index(types if tag==0 else refs,rid,"animation_layout_bad_reference")
        name=type_name(target)
        token=f"0x{(0x02000000 if tag==0 else 0x01000000)+rid:08x}"
        if tag:
            scope=target.ResolutionScope
            need(table_name(scope)=="AssemblyRef","animation_layout_bad_reference_scope")
            expected=identity(scope.row)
            need(re.fullmatch(r"[A-Za-z0-9_.]+",expected[0]) and ".." not in expected[0],
                 "animation_layout_bad_reference_scope")
            path=md.directory/(expected[0]+".dll")
            need(path.is_file() and not path.is_symlink(),"animation_layout_reference_missing")
            net=md.load(path).net.mdtables
            need(identity(one(rows(net,"Assembly"),"animation_layout_reference_scope"))==expected,
                 "animation_layout_reference_scope")
            target=one((t for t in rows(net,"TypeDef") if type_name(t)==name),
                       "animation_layout_reference_definition")
            external_types[token]=name
        parent=getattr(getattr(target,"Extends",None),"row",None)
        need(parent is None or type_name(parent) not in ("System.Enum","System.ValueType"),
             "animation_layout_wrong_reference_kind")
        ref_types[token]=name
        return token

    value_abi={}
    def shape(which):
        if which=="Trilean2":
            return motor.verify_motor_value(md,tables,types,refs,which)
        need(which=="UnityEngine.Vector3[]","animation_layout_unknown_shape")
        if not value_abi:
            ref=motor.metadata_index(refs,8,"animation_layout_missing_vector3")
            unity,vec,module=md.resolve_ref(tables,ref)
            need(module=="UnityEngine.CoreModule" and type_name(vec)=="UnityEngine.Vector3",
                 "animation_layout_vector3_identity")
            motor.prove_signed_base(md,vec,"ValueType")
            motor.verify_sequential(unity,vec,12)
            motor.exact_storage(vec,("x","y","z"),(b"\x06\x0c",)*3)
            need(md.value_layout(unity,vec)[:3]==(12,4,()),"animation_layout_vector3_size")
            value_abi.update(element_token="0x01000008",stride=12,alignment=4,reference_offsets=())
        return 4,4,"0x01000008","szarray"

    ids={id(f):i for i,f in enumerate(raw_fields,1)}
    last=0
    members=[]
    for entry in row.FieldList:
        field=entry.row
        rid=ids.get(id(field),0)
        need(rid>last,"animation_layout_field_order")
        last=rid
        if field.Flags.fdStatic:
            continue
        need(not field.Flags.fdLiteral and not field.Flags.fdHasFieldRVA,"animation_layout_field_flags")
        members.append((f"0x{0x04000000+rid:08x}",str(field.Name),blob(field.Signature)))
    size=append_fields(result,members,resolve,shape)
    component={"assembly":GAME,"assembly_sha256":digest,"abi":"cuphead-arm32-source-component-v1",
               "namespace":"","class":NAME,"typedef_token":int(ANIMATION,16),
               "instance_payload_bytes":size,"inherits_verified_engine_monobehaviour":True}
    result.update(assembly=GAME,assembly_sha256=digest,external_types=external_types,ref_types=ref_types,
                  vector3_array_storage=value_abi,engine_root_payload_prefix=0,authoritative_component=component,
                  covers_runtime_instantiation=False)
    return result


def private_player_animation_layout(path,digest):
    path=Path(path)
    need(path.name==GAME and path.is_file() and not path.is_symlink(),"animation_layout_unsafe_input")
    md=None
    try:
        md=Metadata(path)
        return layout_from_metadata(md,digest)
    except AnimationLayoutError:
        raise
    except Exception:
        raise AnimationLayoutError("animation_layout_original_metadata_unavailable") from None
    finally:
        if md is not None:
            md.close()
