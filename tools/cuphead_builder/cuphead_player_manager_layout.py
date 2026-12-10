"""Raw-linked ARM32 arena layouts for the original collider and weapon managers.

A proved dictionary or delegate field remains a managed reference slot. This
does not manufacture the managed object or execute any manager methods.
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
PARENT = "0x02000a0f"
COLLIDER = "0x02000a19"
WEAPON = "0x02000a39"
CONFIG = {
    COLLIDER: ("LevelPlayerColliderManager",{
        "pairs": (bytes.fromhex("06151225020812a86c"),"collider_pairs"),
        "_state": (bytes.fromhex("0611a868"),"collider_state"),
    }),
    WEAPON: ("LevelPlayerWeaponManager",{
        "currentWeapon": (bytes.fromhex("06118d5c"),"weapon_enum"),
        "currentPose": (bytes.fromhex("0611a8e8"),"weapon_pose"),
    }),
}


class ManagerLayoutError(ValueError):
    """Fixed diagnostic labels; does not disclose paths or extracted values."""


def need(ok,reason):
    if not ok:
        raise ManagerLayoutError(reason)


def append_fields(result,which,members,resolve_class,shape):
    """Append verifier-supplied known slots to an already proved parent prefix."""
    owner_name,special=CONFIG[which]
    end=result["object_sizes"][PARENT]
    seen=set()
    fields={}
    refs={}
    for token,name,sig in members:
        need(token not in result["fields"] and token not in fields,
             "manager_layout_duplicate_field")
        if name in special:
            expected,shape_name=special[name]
            need(sig==expected and name not in seen,"manager_layout_changed_special_field")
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
        need(end<=65532,"manager_layout_capacity")
    need(seen==set(special),"manager_layout_missing_special_field")
    total=(end+3)&-4
    for field in fields.values():
        field["object_size"]=total
    result["fields"].update(fields)
    result["reference_slot_shapes"].update(refs)
    result["inherited_prefixes"][which]=PARENT
    result["object_sizes"][which]=total
    return total


def layout_from_metadata(md,digest,which):
    need(which in CONFIG,"manager_layout_unknown_owner")
    owner_name,_=CONFIG[which]
    need(type(digest) is str and re.fullmatch(r"[a-f0-9]{64}",digest)
         and hashlib.sha256(bytes(md.game.__data__)).hexdigest()==digest,"manager_layout_digest")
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
    row=motor.metadata_index(types,int(which,16)&0xffffff,"manager_layout_owner_missing")
    base=motor.metadata_index(types,0xa0f,"manager_layout_base_missing")
    need(type_name(row)==owner_name and type_name(base)=="AbstractLevelPlayerComponent"
         and row.Flags.tdAutoLayout and not row.Flags.tdExplicitLayout and not row.Flags.tdSequentialLayout
         and table_name(row.Extends)=="TypeDef" and row.Extends.row is base,"manager_layout_hierarchy")
    ref_types=dict(inherited["ref_types"])
    external_types=dict(inherited["external_types"])
    ref_types[which]=owner_name

    def resolve(coded):
        rid,tag=coded>>2,coded&3
        need(tag in (0,1),"manager_layout_bad_reference")
        target=motor.metadata_index(types if tag==0 else refs,rid,"manager_layout_bad_reference")
        name=type_name(target)
        token=f"0x{(0x02000000 if tag==0 else 0x01000000)+rid:08x}"
        if tag:
            scope=target.ResolutionScope
            need(table_name(scope)=="AssemblyRef","manager_layout_bad_reference_scope")
            expected=identity(scope.row)
            need(re.fullmatch(r"[A-Za-z0-9_.]+",expected[0]) and ".." not in expected[0],
                 "manager_layout_bad_reference_scope")
            path=md.directory/(expected[0]+".dll")
            need(path.is_file() and not path.is_symlink(),"manager_layout_reference_missing")
            net=md.load(path).net.mdtables
            need(identity(one(rows(net,"Assembly"),"manager_layout_reference_scope"))==expected,
                 "manager_layout_reference_scope")
            target=one((t for t in rows(net,"TypeDef") if type_name(t)==name),
                       "manager_layout_reference_definition")
            external_types[token]=name
        parent=getattr(getattr(target,"Extends",None),"row",None)
        need(parent is None or type_name(parent) not in ("System.Enum","System.ValueType"),
             "manager_layout_wrong_reference_kind")
        ref_types[token]=name
        return token

    dictionary_shape={}

    def exact_local(name,rid,parent_rid=None):
        target=motor.metadata_index(types,rid,"manager_layout_type_missing")
        need(type_name(target)==name,"manager_layout_type_identity")
        nested=[n.EnclosingClass.row for n in rows(tables,"NestedClass") if n.NestedClass.row is target]
        if parent_rid is None:
            need(not nested,"manager_layout_wrong_declaring_type")
        else:
            need(nested==[types[parent_rid-1]],"manager_layout_wrong_declaring_type")
        return target

    def shape(shape_name):
        if shape_name=="collider_pairs":
            # The exact closed dictionary is a managed ref. Authenticate the
            # signed root and local nested class without claiming dictionary ABI.
            definition=motor.metadata_index(refs,9,"manager_layout_dictionary_missing")
            scope=definition.ResolutionScope
            need(type_name(definition)=="System.Collections.Generic.Dictionary`2"
                 and table_name(scope)=="AssemblyRef"
                 and identity(scope.row)[0]=="mscorlib"
                 and identity(scope.row)[-1]==bytes.fromhex("b77a5c561934e089")
                 and resolve(0x25)=="0x01000009","manager_layout_wrong_dictionary")
            exact_local("ColliderProperties",0xa1b,0xa19)
            need(resolve(0x286c)=="0x02000a1b","manager_layout_wrong_dictionary_value")
            dictionary_shape.update(generic_definition="0x01000009",
                                    key="System.Int32",value="0x02000a1b")
            return 4,4,"0x02000a1b","closed_dictionary_ref"
        kinds={"collider_state":("State",0xa1a,0xa19),
               "weapon_enum":("Weapon",0x357,None),
               "weapon_pose":("Pose",0xa3a,0xa39)}
        need(shape_name in kinds,"manager_layout_unknown_shape")
        enum=exact_local(*kinds[shape_name])
        motor.prove_signed_base(md,enum,"Enum")
        value=motor.exact_storage(enum,("value__",),(b"\x06\x08",))[0]
        need(value.Flags.fdRTSpecialName and value.Flags.fdSpecialName,"manager_layout_enum_storage")
        return 4,4,None,None

    ids={id(f):i for i,f in enumerate(raw_fields,1)}
    last=0
    members=[]
    for entry in row.FieldList:
        field=entry.row
        rid=ids.get(id(field),0)
        need(rid>last,"manager_layout_field_order")
        last=rid
        if field.Flags.fdStatic:
            continue
        need(not field.Flags.fdLiteral and not field.Flags.fdHasFieldRVA,"manager_layout_field_flags")
        members.append((f"0x{0x04000000+rid:08x}",str(field.Name),blob(field.Signature)))
    size=append_fields(result,which,members,resolve,shape)
    component={"assembly":GAME,"assembly_sha256":digest,"abi":"cuphead-arm32-source-component-v1",
               "namespace":"","class":owner_name,"typedef_token":int(which,16),
               "instance_payload_bytes":size,"inherits_verified_engine_monobehaviour":True}
    result.update(assembly=GAME,assembly_sha256=digest,external_types=external_types,ref_types=ref_types,
                  closed_dictionary_shape=dictionary_shape,engine_root_payload_prefix=0,authoritative_component=component,
                  covers_runtime_instantiation=False)
    return result


def private_player_manager_layout(path,digest,which):
    path=Path(path)
    need(path.name==GAME and path.is_file() and not path.is_symlink(),"manager_layout_unsafe_input")
    md=None
    try:
        md=Metadata(path)
        return layout_from_metadata(md,digest,which)
    except ManagerLayoutError:
        raise
    except Exception:
        raise ManagerLayoutError("manager_layout_original_metadata_unavailable") from None
    finally:
        if md is not None:
            md.close()
