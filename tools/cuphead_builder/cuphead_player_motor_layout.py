"""Digest-scoped ARM32 payload for the original on-foot motor hierarchy.

Unity engine state is external. This proves allocation spans and field identities,
not serialized values, executable lifecycle, or the Linux/Windows Mono layout.
"""
import hashlib
from pathlib import Path
import re

try:
    from .cuphead_collision_layout import Metadata, blob, identity, one, rows, table_name, type_name
    from .cuphead_playerinput_layout import field_shape, prove_local_enum_i4
except ImportError:
    from cuphead_collision_layout import Metadata, blob, identity, one, rows, table_name, type_name
    from cuphead_playerinput_layout import field_shape, prove_local_enum_i4

GAME = "Assembly-CSharp.dll"
CHAIN = ((0x35c, "AbstractMonoBehaviour"), (0x9c8, "AbstractPausableComponent"),
         (0x3ea, "AbstractCollidableObject"), (0x9d1, "AbstractPlayerComponent"),
         (0xa0f, "AbstractLevelPlayerComponent"), (0xa1f, "LevelPlayerMotor"))
MOTOR = "0x02000a1f"
EXACT_SHAPES = {
    (MOTOR, "<LookDirection>k__BackingField", bytes.fromhex("06118e00")): "Trilean2",
    (MOTOR, "<TrueLookDirection>k__BackingField", bytes.fromhex("06118e00")): "Trilean2",
    (MOTOR, "<MoveDirection>k__BackingField", bytes.fromhex("06118e00")): "Trilean2",
    (MOTOR, "lastPositionFixed", bytes.fromhex("06112d")): "UnityEngine.Vector2",
    (MOTOR, "lastPosition", bytes.fromhex("06112d")): "UnityEngine.Vector2",
    (MOTOR, "hitBuffer", bytes.fromhex("061d118101")): "RaycastHit2D[]",
    (MOTOR, "exFirePose", bytes.fromhex("0611a8e8")): "LevelPlayerWeaponManager.Pose",
    (MOTOR, "bufferedInput", bytes.fromhex("0611a884")): "LevelPlayerMotor.BufferedInput",
    ("0x020003ea", "collisionChildren", bytes.fromhex("061512050112ac8c")): "List<CollisionChild>",
}

class MotorLayoutError(ValueError):
    """A fixed safe reason string, without private metadata or file paths."""


def need(condition, reason):
    if not condition:
        raise MotorLayoutError(reason)


def metadata_index(items, rid, reason):
    need(type(rid) is int and 0 < rid <= len(items), reason)
    return items[rid-1]


def assemble(chain, resolve_reference, prove_enum, prove_shape):
    """Build the same ARM32 prefix-aligned ABI used by PlayerInput."""
    fields, sizes, prefixes, refs = {}, {}, {}, {}
    offset = 0
    parent = None
    seen_special = set()
    slots = {(owner,name):sig for owner,name,sig in EXACT_SHAPES}
    for token, name, members in chain:
        need(token not in sizes, "motor_layout_duplicate_type")
        if parent is not None:
            prefixes[token] = parent
        allocated = []
        for member, label, sig in members:
            need(member not in fields and all(r[0]!=member for r in allocated),
                 "motor_layout_duplicate_field")
            expected = slots.get((token,label))
            if expected is not None:
                need(expected==sig and (token,label) not in seen_special,"motor_layout_changed_named_slot")
                seen_special.add((token,label))
            special = EXACT_SHAPES.get((token,label,sig))
            if special:
                size, alignment, target, kind = prove_shape(special)
            else:
                size, alignment, target, kind = field_shape(sig, resolve_reference, prove_enum)
            offset = (offset+alignment-1)&-alignment
            allocated.append((member,label,sig,offset,size,target,kind))
            offset += size
            need(offset <= 65532, "motor_layout_capacity")
        offset = (offset+3)&-4
        sizes[token] = offset
        for member,label,sig,off,size,target,kind in allocated:
            fields[member] = dict(owner=name,owner_token=token,symbol=name+"::"+label,
                                  signature_hex=sig.hex(),offset=off,object_size=offset)
            if kind is not None:
                refs[member] = dict(shape=kind,raw_type_token=target,width=size)
        parent = token
    need(seen_special==set(slots),"motor_layout_missing_named_slot")
    return dict(fields=fields,object_sizes=sizes,inherited_prefixes=prefixes,reference_slot_shapes=refs)


def prove_signed_base(md, row, kind):
    base=row.Extends
    need(table_name(base)=="TypeRef" and type_name(base.row)=="System."+kind,
         "motor_layout_signed_base")
    scope=base.row.ResolutionScope
    need(table_name(scope)=="AssemblyRef","motor_layout_signed_base_scope")
    expected=identity(scope.row)
    need(expected[0]=="mscorlib" and expected[-1]==bytes.fromhex("b77a5c561934e089"),
         "motor_layout_signed_base_scope")
    path=md.directory/"mscorlib.dll"
    need(path.is_file() and not path.is_symlink(),"motor_layout_signed_base_scope")
    tables=md.load(path).net.mdtables
    need(identity(one(rows(tables,"Assembly"),"motor_layout_signed_base_scope"))==expected
         and sum(type_name(t)=="System."+kind for t in rows(tables,"TypeDef"))==1,
         "motor_layout_signed_base_scope")


def exact_storage(row,names,sigs):
    fs=[edge.row for edge in row.FieldList if not edge.row.Flags.fdStatic]
    need(tuple(str(x.Name) for x in fs)==names and tuple(blob(x.Signature) for x in fs)==sigs
         and all(not x.Flags.fdHasFieldRVA and not x.Flags.fdLiteral for x in fs),
         "motor_layout_unexpected_value_fields")
    return fs


def verify_sequential(tables,row,width):
    need(row.Flags.tdSequentialLayout and not row.Flags.tdExplicitLayout and not row.Flags.tdAutoLayout,
         "motor_layout_not_sequential")
    layout=[entry for entry in rows(tables,"ClassLayout") if entry.Parent.row is row]
    need(len(layout)<=1 and (not layout or
         (layout[0].PackingSize in (0,4,8,16,32,64,128) and layout[0].ClassSize in (0,width))),
         "motor_layout_value_packing")


def verify_motor_value(md,tables,types,typerefs,special):
    if special=="Trilean2":
        inner=metadata_index(types,0x37f,"motor_layout_missing_trilean")
        outer=metadata_index(types,0x380,"motor_layout_missing_trilean")
        need(type_name(inner)=="Trilean" and type_name(outer)=="Trilean2","motor_layout_trilean_identity")
        prove_signed_base(md,inner,"ValueType")
        prove_signed_base(md,outer,"ValueType")
        verify_sequential(tables,inner,4)
        verify_sequential(tables,outer,8)
        exact_storage(inner,("value",),(b"\x06\x08",))
        exact_storage(outer,("x","y"),(bytes.fromhex("06118dfc"),)*2)
        return 8,4,None,None
    if special=="UnityEngine.Vector2":
        ref=metadata_index(typerefs,0xb,"motor_layout_missing_vector2")
        unity,vec,module=md.resolve_ref(tables,ref)
        need(module=="UnityEngine.CoreModule" and type_name(vec)==special,"motor_layout_vector2_identity")
        prove_signed_base(md,vec,"ValueType")
        verify_sequential(unity,vec,8)
        exact_storage(vec,("x","y"),(b"\x06\x0c",)*2)
        need(md.value_layout(unity,vec)[:3]==(8,4,()),"motor_layout_vector2_size")
        return 8,4,None,None
    if special in ("LevelPlayerWeaponManager.Pose","LevelPlayerMotor.BufferedInput"):
        rid,parent,name=(0xa3a,0xa39,"Pose") if special=="LevelPlayerWeaponManager.Pose" else (0xa21,0xa1f,"BufferedInput")
        row=metadata_index(types,rid,"motor_layout_enum_missing")
        need(type_name(row)==name and
             any(n.NestedClass.row is row and n.EnclosingClass.row is types[parent-1]
                 for n in rows(tables,"NestedClass")),"motor_layout_enum_identity")
        prove_signed_base(md,row,"Enum")
        fs=exact_storage(row,("value__",),(b"\x06\x08",))
        need(fs[0].Flags.fdRTSpecialName and fs[0].Flags.fdSpecialName,
             "motor_layout_enum_storage")
        return 4,4,None,None
    raise MotorLayoutError("motor_layout_unknown_inline_value")


def layout_from_metadata(md, digest):
    need(type(digest) is str and re.fullmatch(r"[a-f0-9]{64}",digest)
         and hashlib.sha256(bytes(md.game.__data__)).hexdigest()==digest,
         "motor_layout_digest")
    tables=md.game.net.mdtables
    asm, types, typerefs, fields=(rows(tables,k) for k in ("Assembly","TypeDef","TypeRef","Field"))
    need(len(asm)==1 and str(asm[0].Name)=="Assembly-CSharp","motor_layout_scope")
    field_ids={id(row):i for i,row in enumerate(fields,1)}
    ref_types, external_types, enum_cache = {}, {}, set()

    def resolve(coded):
        rid,tag=coded>>2,coded&3
        need(tag in (0,1),"motor_layout_bad_reference")
        row=metadata_index(types if tag==0 else typerefs,rid,"motor_layout_bad_reference")
        name=type_name(row)
        token=f"0x{(0x02000000 if tag==0 else 0x01000000)+rid:08x}"
        if tag:
            scope=row.ResolutionScope
            need(table_name(scope)=="AssemblyRef","motor_layout_bad_reference_scope")
            expected=identity(scope.row)
            need(re.fullmatch(r"[A-Za-z0-9_.]+",expected[0]) and ".." not in expected[0],
                 "motor_layout_bad_reference_scope")
            path=md.directory/(expected[0]+".dll")
            need(path.is_file() and not path.is_symlink(),"motor_layout_reference_missing")
            external=md.load(path).net.mdtables
            need(identity(one(rows(external,"Assembly"),"motor_layout_reference_scope"))==expected,
                 "motor_layout_reference_scope")
            row=one((t for t in rows(external,"TypeDef") if type_name(t)==name),
                    "motor_layout_reference_definition")
            external_types[token]=name
        base=getattr(getattr(row,"Extends",None),"row",None)
        need(base is None or type_name(base) not in ("System.Enum","System.ValueType"),
             "motor_layout_wrong_reference_kind")
        ref_types[token]=name
        return token

    def prove_enum(coded):
        if coded not in enum_cache:
            prove_local_enum_i4(md,types,coded)
            enum_cache.add(coded)

    chain=[]
    previous=None
    for rid,name in CHAIN:
        row=metadata_index(types,rid,"motor_layout_missing_type")
        need(type_name(row)==name and row.Flags.tdAutoLayout and not row.Flags.tdExplicitLayout
             and not row.Flags.tdSequentialLayout,"motor_layout_type_identity")
        base=row.Extends
        if previous is None:
            need(table_name(base)=="TypeRef" and type_name(base.row)=="UnityEngine.MonoBehaviour"
                 and table_name(base.row.ResolutionScope)=="AssemblyRef"
                 and str(base.row.ResolutionScope.row.Name)=="UnityEngine.CoreModule",
                 "motor_layout_wrong_engine_root")
            root_rid=next((i for i,r in enumerate(typerefs,1) if r is base.row),0)
            resolve((root_rid<<2)|1)
        else:
            need(table_name(base)=="TypeDef" and base.row is previous,
                 "motor_layout_wrong_parent")
        token=f"0x{0x02000000+rid:08x}"
        ref_types[token]=name
        members=[]
        last=0
        for edge in row.FieldList:
            field=edge.row
            member=field_ids.get(id(field),0)
            need(member>last,"motor_layout_field_order")
            last=member
            if field.Flags.fdStatic:
                continue
            need(not field.Flags.fdLiteral and not field.Flags.fdHasFieldRVA,"motor_layout_field_flags")
            members.append((f"0x{0x04000000+member:08x}",str(field.Name),blob(field.Signature)))
        chain.append((token,name,members))
        previous=row
    shapes={}
    array_abi={}
    def prove_shape(special):
        if special in shapes:
            return shapes[special]
        if special=="RaycastHit2D[]":
            module,width,alignment,gc_slots,_=md.prove()
            hit,a=md.binding
            need((module,width,alignment,gc_slots,hit,a["tag"])==
                 ("UnityEngine.Physics2DModule",36,4,(32,),"0x01000040","0x02d00001"),
                 "motor_layout_hit_buffer_shape")
            md.prove_hit_access()
            array_abi.update(a,element_token=hit,length=25)
            result=(4,4,hit,"mapped_szarray")
        elif special=="List<CollisionChild>":
            outer=metadata_index(typerefs,1,"motor_layout_list_missing")
            asmref=outer.ResolutionScope
            need(type_name(outer)=="System.Collections.Generic.List`1"
                 and table_name(asmref)=="AssemblyRef"
                 and identity(asmref.row)[0]=="mscorlib"
                 and identity(asmref.row)[-1]==bytes.fromhex("b77a5c561934e089")
                 and resolve(5)=="0x01000001"
                 and resolve(0x2c8c)=="0x02000b23"
                 and ref_types["0x02000b23"]=="CollisionChild","motor_layout_list_type")
            result=(4,4,"0x02000b23","closed_list_ref")
        else:
            result=verify_motor_value(md,tables,types,typerefs,special)
        shapes[special]=result
        return result

    result=assemble(chain,resolve,prove_enum,prove_shape)
    need(bool(array_abi) and set(shapes)==set(EXACT_SHAPES.values()),"motor_layout_incomplete_original_shapes")
    token=MOTOR
    size=result["object_sizes"][token]
    need(0<size and len(result["fields"])>0,"motor_layout_empty")
    # Format consumed by the trusted native prefab binder. Only actual
    # raw-metadata-backed results reach this capability, never archive fixtures.
    component={"assembly":GAME,"assembly_sha256":digest,"abi":"cuphead-arm32-source-component-v1",
               "namespace":"","class":"LevelPlayerMotor","typedef_token":int(token,16),
               "instance_payload_bytes":size,"inherits_verified_engine_monobehaviour":True}
    result.update(assembly=GAME,assembly_sha256=digest,external_types=external_types,ref_types=ref_types,
                  engine_root_payload_prefix=0,authoritative_component=component,hit_buffer_abi=array_abi,
                  covers_runtime_instantiation=False)
    return result


def private_player_motor_layout(path,digest):
    path=Path(path)
    need(path.name==GAME and path.is_file() and not path.is_symlink(),"motor_layout_unsafe_input")
    md=None
    try:
        md=Metadata(path)
        return layout_from_metadata(md,digest)
    except MotorLayoutError:
        raise
    except Exception:
        raise MotorLayoutError("motor_layout_original_metadata_unavailable") from None
    finally:
        if md is not None:
            md.close()
