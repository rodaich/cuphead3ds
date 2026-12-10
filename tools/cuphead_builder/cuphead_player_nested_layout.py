"""Private exact ABI for scoped on-foot prefab component candidates.

Only raw source metadata provides allocation sizes. Serialized MonoScript
scopes can establish membership, never provide field layouts or authorize
lifecycle, and are not emitted by this module's report.
"""
import argparse
import hashlib
import json
from pathlib import Path

try:
    from . import cuphead_player_motor_layout as motor
    from .cuphead_collision_layout import Metadata, blob, one, rows, table_name, type_name
    from .cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
    from .cuphead_playerinput_layout import field_shape
    from .cuphead_prefab_binding import BATCH_LIMIT, scoped_identity
except ImportError:
    import cuphead_player_motor_layout as motor
    from cuphead_collision_layout import Metadata, blob, one, rows, table_name, type_name
    from cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
    from cuphead_playerinput_layout import field_shape
    from cuphead_prefab_binding import BATCH_LIMIT, scoped_identity

GAME = "Assembly-CSharp.dll"
RECOLOR = "0x02000ad2"
SHADOW = "0x02000a38"
LEVEL_COMPONENT = "0x02000a0f"
MONO_COMPONENT = "0x0200035c"
PARRY_ANIMATOR = "0x02000a34"
SCREEN_EFFECT = "0x02000a42"
DAMAGE_RECEIVER_CHILD = "0x02000af5"
ANIMATABLE_SORTING = "0x02000b0c"
CONFIG = {
    RECOLOR: ("PlayerRecolorHandler", None, (
        (0x48f3, "chaliceRenderer", "061241"),
    )),
    SHADOW: ("LevelPlayerShadow", LEVEL_COMPONENT, (
        (0x4567, "maxDistance", "0608"),
        (0x4568, "shadowSprites", "061d1239"),
        (0x4569, "shadow", "06120d"),
        (0x456a, "spriteRenderer", "061241"),
        (0x456b, "groundMask", "0608"),
        (0x456c, "ceilingMask", "0608"),
    )),
    PARRY_ANIMATOR: ("LevelPlayerParryAnimator", MONO_COMPONENT, (
        (0x4557, "sprites", "061d1239"),
        (0x4558, "r", "061241"),
    )),
    SCREEN_EFFECT: ("PlayerScreenEffectController", MONO_COMPONENT, (
        (0x45af, "dontCenter", "0602"),
        (0x45b0, "spriteRenderers", "061d1241"),
    )),
    DAMAGE_RECEIVER_CHILD: ("DamageReceiverChild", MONO_COMPONENT, (
        (0x499d, "receiver", "0612abc8"),
    )),
    ANIMATABLE_SORTING: ("AnimatableSortingOrder", None, (
        (0x4a5e, "sr", "061241"),
        (0x4a5f, "sortingLayer", "060c"),
    )),
}
SIZES = {RECOLOR:4, SHADOW:76, PARRY_ANIMATOR:40, SCREEN_EFFECT:40,
         DAMAGE_RECEIVER_CHILD:36, ANIMATABLE_SORTING:8}
PARENT_NAMES = {MONO_COMPONENT:"AbstractMonoBehaviour", LEVEL_COMPONENT:"AbstractLevelPlayerComponent"}
PARENT_SIZES = {MONO_COMPONENT:32, LEVEL_COMPONENT:52}
EXTENSION_CTORS = {
    PARRY_ANIMATOR: (0x3e1c, 0x06000954),
    SCREEN_EFFECT: (0x3e9b, 0x06000954),
    DAMAGE_RECEIVER_CHILD: (0x4400, 0x06000954),
    ANIMATABLE_SORTING: (0x44a3, 0x0a00042d),
}
ENGINE_REFS = {3: "UnityEngine.Transform", 14: "UnityEngine.Sprite", 16: "UnityEngine.SpriteRenderer"}
MAPS = ("fields", "object_sizes", "inherited_prefixes", "reference_slot_shapes")


class NestedLayoutError(ValueError):
    """Fixed safe reasons only."""


def need(ok, reason):
    if not ok:
        raise NestedLayoutError(reason)


def append_exact_fields(result, which, raw_members, resolve):
    name, parent, expected = CONFIG[which]
    need(tuple((rid, label, sig.hex()) for rid,label,sig in raw_members)==expected,
         "nested_layout_unverified_fields")
    offset = 0 if parent is None else result["object_sizes"][parent]
    need(parent is None or offset == PARENT_SIZES[parent], "nested_layout_unverified_parent_size")
    fields, refs = {}, {}
    for rid,label,sig in raw_members:
        token = f"0x{0x04000000+rid:08x}"
        need(token not in result["fields"], "nested_layout_duplicate_field")
        width, alignment, target, kind = field_shape(sig, resolve)
        offset = (offset+alignment-1)&-alignment
        fields[token] = dict(owner=name, owner_token=which, symbol=name+"::"+label,
                             signature_hex=sig.hex(), offset=offset)
        if kind:
            refs[token] = dict(shape=kind, raw_type_token=target, width=width)
        offset += width
    size = (offset+3)&-4
    need(size == SIZES[which], "nested_layout_unverified_size")
    for f in fields.values():
        f["object_size"] = size
    result["fields"].update(fields)
    result["reference_slot_shapes"].update(refs)
    result["object_sizes"][which] = size
    if parent is not None:
        result["inherited_prefixes"][which] = parent
    return size


def layout_from_metadata(md, digest, which):
    need(which in CONFIG, "nested_layout_unknown_owner")
    need(type(digest) is str and hashlib.sha256(bytes(md.game.__data__)).hexdigest()==digest,
         "nested_layout_wrong_digest")
    name, parent, _ = CONFIG[which]
    tables = md.game.net.mdtables
    asm = one(rows(tables, "Assembly"), "nested_layout_wrong_game_identity")
    need(str(asm.Name) == GAME[:-4], "nested_layout_wrong_game_identity")
    types, refs, fields = (rows(tables,k) for k in ("TypeDef","TypeRef","Field"))
    td = motor.metadata_index(types, int(which,16)&0xffffff, "nested_layout_no_definition")
    need(type_name(td)==name and str(td.TypeNamespace)=="" and not td.Flags.tdAbstract
         and not td.Flags.tdInterface and td.Flags.tdAutoLayout and not td.Flags.tdSequentialLayout
         and not td.Flags.tdExplicitLayout
         and not any(r.NestedClass.row is td for r in rows(tables,"NestedClass"))
         and not any(r.Owner.row is td for r in rows(tables,"GenericParam")),
         "nested_layout_wrong_definition")
    result = {label: {} for label in MAPS}
    ref_types, external_types = {}, {}
    base = td.Extends

    def resolve_unity(ref, expected):
        scope = ref.ResolutionScope
        need(table_name(scope)=="AssemblyRef" and str(scope.row.Name)=="UnityEngine.CoreModule"
             and type_name(ref)==expected, "nested_layout_wrong_engine_reference")
        path = md.directory/"UnityEngine.CoreModule.dll"
        need(path.is_file() and not path.is_symlink(), "nested_layout_missing_engine")
        _, engine_type, module = md.resolve_ref(tables,ref)
        need(module=="UnityEngine.CoreModule" and type_name(engine_type)==expected
             and not engine_type.Flags.tdInterface, "nested_layout_wrong_engine_definition")
        base_row = getattr(engine_type.Extends, "row", None)
        need(base_row is not None and type_name(base_row) not in ("System.ValueType","System.Enum"),
             "nested_layout_wrong_engine_definition")

    def resolve_game_reference(coded):
        rid, tag = coded>>2, coded&3
        need(which == DAMAGE_RECEIVER_CHILD and tag == 0 and rid == 0xaf2,
             "nested_layout_unverified_reference")
        return define_game_reference(md, digest, types, rid, ref_types)

    if parent is None:
        need(table_name(base)=="TypeRef", "nested_layout_wrong_parent")
        resolve_unity(base.row, "UnityEngine.MonoBehaviour")
    else:
        base_type = motor.metadata_index(types,int(parent,16)&0xffffff,"nested_layout_wrong_parent")
        need(table_name(base)=="TypeDef" and base.row is base_type
             and type_name(base_type)==PARENT_NAMES[parent], "nested_layout_wrong_parent")
        inherited = motor.layout_from_metadata(md,digest)
        keep = set()
        for rid,_ in motor.CHAIN[:-1]:
            token = f"0x{0x02000000+rid:08x}"
            keep.add(token)
            if token == parent:
                break
        own_fields = {k:v for k,v in inherited["fields"].items() if v["owner_token"] in keep}
        result.update(fields=own_fields,
                      object_sizes={k:v for k,v in inherited["object_sizes"].items() if k in keep},
                      inherited_prefixes={k:v for k,v in inherited["inherited_prefixes"].items() if k in keep},
                      reference_slot_shapes={k:v for k,v in inherited["reference_slot_shapes"].items()
                                             if k in own_fields})
        ref_types.update(inherited["ref_types"])
        external_types.update(inherited["external_types"])

    def resolve(coded):
        rid, tag = coded>>2, coded&3
        if tag == 0:
            return resolve_game_reference(coded)
        need(tag==1 and rid in ENGINE_REFS,"nested_layout_unverified_reference")
        resolve_unity(motor.metadata_index(refs,rid,"nested_layout_unverified_reference"),ENGINE_REFS[rid])
        token = f"0x{0x01000000+rid:08x}"
        ref_types[token] = external_types[token] = ENGINE_REFS[rid]
        return token

    ids = {id(row):rid for rid,row in enumerate(fields,1)}
    members = []
    last = 0
    for field in td.FieldList:
        row = field.row
        rid = ids.get(id(row),0)
        need(rid>last,"nested_layout_invalid_field_order")
        last = rid
        if row.Flags.fdStatic:
            continue
        need(not row.Flags.fdLiteral and not row.Flags.fdHasFieldRVA
             and not row.Flags.fdHasFieldMarshal,"nested_layout_invalid_field")
        members.append((rid,str(row.Name),blob(row.Signature)))
    size = append_exact_fields(result,which,members,resolve)
    if which in EXTENSION_CTORS:
        verify_constructor(md, tables, td, which, base, resolve_unity)
    ref_types[which] = name
    cap = dict(assembly=GAME, assembly_sha256=digest, abi="cuphead-arm32-source-component-v1",
               typedef_token=int(which,16), namespace="", **{"class":name},
               instance_payload_bytes=size, inherits_verified_engine_monobehaviour=True)
    return dict(**result, assembly=GAME, assembly_sha256=digest, ref_types=ref_types,
                external_types=external_types, engine_root_payload_prefix=0, authoritative_component=cap,
                covers_runtime_instantiation=False)


def define_game_reference(md, digest, types, rid, ref_types):
    target = motor.metadata_index(types, rid, "nested_layout_unverified_reference")
    parent = target.Extends
    base = motor.metadata_index(types, 0x9c8, "nested_layout_unverified_reference")
    need(type_name(target) == "DamageReceiver" and table_name(parent) == "TypeDef"
         and parent.row is base and not target.Flags.tdInterface,
         "nested_layout_wrong_game_reference")
    # Prove that this exact parent belongs to the original managed Unity chain.
    known = motor.layout_from_metadata(md,digest)
    need(known["ref_types"].get("0x020009c8") == "AbstractPausableComponent",
         "nested_layout_wrong_game_reference_parent")
    token = f"0x{0x02000000+rid:08x}"
    ref_types[token] = "DamageReceiver"
    return token


def verify_constructor(md, tables, owner, which, base, resolve_unity):
    """Prove exact direct parent constructor target and raw IL, not lifecycle."""
    rid, target = EXTENSION_CTORS[which]
    methods = rows(tables,"MethodDef")

    def plain_ctor(row):
        return (str(row.Name)==".ctor" and blob(row.Signature)==b"\x20\x00\x01"
                and not row.Flags.mdStatic and row.Flags.mdSpecialName and row.Flags.mdRTSpecialName)

    method = motor.metadata_index(methods, rid, "nested_layout_missing_ctor")
    need(plain_ctor(method) and any(x.row is method for x in owner.MethodList)
         and int(method.Rva)>0, "nested_layout_wrong_ctor")
    body = CilMethodBody(_DnfileMethodBodyReader(md.game, method))
    ins = body.instructions
    need(not body.exception_handlers and [x.opcode.name for x in ins]==["ldarg.0","call","ret"]
         and getattr(ins[1].operand,"value",None)==target, "nested_layout_wrong_ctor_body")
    if target>>24 == 6:
        parent_ctor = motor.metadata_index(methods,target&0xffffff,"nested_layout_missing_parent_ctor")
        need(plain_ctor(parent_ctor) and table_name(base)=="TypeDef"
             and any(x.row is parent_ctor for x in base.row.MethodList),
             "nested_layout_wrong_parent_ctor")
    else:
        ref = motor.metadata_index(rows(tables,"MemberRef"), target&0xffffff,
                                   "nested_layout_missing_parent_ctor")
        need(table_name(base)=="TypeRef" and table_name(ref.Class)=="TypeRef"
             and ref.Class.row is base.row and str(ref.Name)==".ctor"
             and blob(ref.Signature)==b"\x20\x00\x01", "nested_layout_wrong_parent_ctor")
        resolve_unity(base.row,"UnityEngine.MonoBehaviour")
        _, root, _ = md.resolve_ref(tables,base.row)
        need(sum(plain_ctor(x.row) for x in root.MethodList)==1,
             "nested_layout_wrong_parent_ctor")


def candidate_coverage(plan, candidates=None):
    """Count independently specified candidates strictly by serialized scope."""
    need(isinstance(plan,dict) and plan.get("status")=="verified_original_player_template_structure"
         and plan.get("covers_runtime_instantiation") is False
         and plan.get("covers_reference_materialization") is False, "nested_layout_unverified_plan")
    owners = plan["owners"]
    need(isinstance(owners,list) and 0<len(owners)<=BATCH_LIMIT
         and all(isinstance(x["components"],list) for x in owners)
         and len(owners)+sum(len(x["components"]) for x in owners)<=BATCH_LIMIT,
         "nested_layout_bad_plan_capacity")
    candidates = tuple(CONFIG) if candidates is None else tuple(candidates)
    scopes = {(GAME,"",CONFIG[key][0]) for key in candidates}
    matches = set()
    count = 0
    seen = set()
    for owner in owners:
        for ordinal, comp in enumerate(owner["components"]):
            ident = scoped_identity(comp["identity"])
            need(ident[:2] not in seen and type(comp["ordinal"]) is int and comp["ordinal"]==ordinal,
                 "nested_layout_bad_component")
            seen.add(ident[:2])
            if ident[2] != "MonoBehaviour":
                continue
            scope = comp["script"]
            need(isinstance(scope,(tuple,list)) and len(scope)==4
                 and all(type(x) is str for x in scope[:3]),"nested_layout_bad_scope")
            scoped_identity(scope[3],{"MonoScript"})
            assembly, namespace, name = scope[:3]
            exact = (GAME if assembly==GAME[:-4] else assembly,namespace,name)
            if exact in scopes:
                matches.add(exact)
                count += 1
    return len(matches),count


def extension_scalars(plan,digest,verified_layouts):
    """Return only real scoped scalar writes for matched extension scripts."""
    try:
        from .cuphead_prefab_scalar_source import _bind_scalar_rows
    except ImportError:
        from cuphead_prefab_scalar_source import _bind_scalar_rows
    verified = set()
    for key,name,_ in verified_layouts:
        need(key in EXTENSION_CTORS and CONFIG[key][0]==name and key not in verified
             and candidate_coverage(plan,(key,))[1]>0,"nested_layout_unverified_scalar_scope")
        verified.add(key)
    return _bind_scalar_rows(plan,digest,verified_layouts)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private_plan",type=Path)
    parser.add_argument("managed_index",type=Path)
    parser.add_argument("original_dll",type=Path)
    parser.add_argument("--verify-scalar-arm11",default=None)
    args = parser.parse_args(argv)
    stage = "inputs"
    meta = None
    try:
        p = args.original_dll
        need(p.name==GAME and p.is_file() and not p.is_symlink(),"nested_layout_unsafe_source")
        with p.open("rb") as f:
            digest = hashlib.file_digest(f,"sha256").hexdigest()
        index = json.loads(args.managed_index.read_text(encoding="utf-8"))
        need([a.get("sha256") for a in index["assemblies"] if a.get("file")==GAME]==[digest],
             "nested_layout_wrong_digest")
        plan = json.loads(args.private_plan.read_text(encoding="utf-8"))
        need(plan.get("schema")==1,"nested_layout_unknown_schema")
        stage = "raw_layouts"
        meta = Metadata(p)
        for candidate in (RECOLOR,SHADOW):
            layout_from_metadata(meta,digest,candidate)
        stage = "candidate_membership"
        kinds,count = candidate_coverage(plan["plan"],(RECOLOR,SHADOW))
        extensions = [key for key in EXTENSION_CTORS if candidate_coverage(plan["plan"],(key,))[1]]
        stage = "extension_layouts"
        extension_layouts = [(key,CONFIG[key][0],layout_from_metadata(meta,digest,key))
                             for key in extensions]
        extra_kinds,extra_count = candidate_coverage(plan["plan"],extensions)
        stage = "extension_scalars"
        scalar_rows = extension_scalars(plan["plan"],digest,extension_layouts)
        write_count = len(scalar_rows.writes)
        round_trip = None
        if args.verify_scalar_arm11:
            try:
                from .cuphead_prefab_scalar_source import execute_scalar_writes_arm11
            except ImportError:
                from cuphead_prefab_scalar_source import execute_scalar_writes_arm11
            stage = "extension_scalar_arm11"
            round_trip = execute_scalar_writes_arm11(scalar_rows,args.verify_scalar_arm11)
        print(json.dumps(dict(status="verified_nested_candidate_coverage",candidate_types=kinds,
                              candidate_rows=count,extension_types=extra_kinds,extension_rows=extra_count,
                              extension_scalar_writes=write_count,arm11_extension_scalar_writes=round_trip,
                              covers_runtime_instantiation=False),sort_keys=True))
        return 0
    except Exception:
        print(json.dumps(dict(status="unverified_nested_candidate_coverage",stage=stage),sort_keys=True))
        return 1
    finally:
        if meta is not None:
            meta.close()


if __name__ == "__main__":
    raise SystemExit(main())
