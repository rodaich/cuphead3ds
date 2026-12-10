"""Port-defined canonical ARM32 payload for the exact original PlayerDeathEffect."""
from hashlib import sha256

try:
    from .cuphead_collision_layout import blob, rows, table_name, type_name
    from .cuphead_player_controller_layout import assemble, prove_mode_enum, PLAYER_MODE
    from .cuphead_player_motor_layout import layout_from_metadata as motor_layout
    from .cuphead_playerinput_layout import prove_local_enum_i4
    from .cuphead_player_death_factory_proof import signed_clr
    from .cuphead_player_revive_event_proof import prove_player_revive_events, PRE, REV, EFFECT, DELEGATE
    from .cuphead_transform_list_proof import GAME, at
except ImportError:
    from cuphead_collision_layout import blob, rows, table_name, type_name
    from cuphead_player_controller_layout import assemble, prove_mode_enum, PLAYER_MODE
    from cuphead_player_motor_layout import layout_from_metadata as motor_layout
    from cuphead_playerinput_layout import prove_local_enum_i4
    from cuphead_player_death_factory_proof import signed_clr
    from cuphead_player_revive_event_proof import prove_player_revive_events, PRE, REV, EFFECT, DELEGATE
    from cuphead_transform_list_proof import GAME, at

BASE_RID=0x35c
BASE=f"0x{0x02000000|BASE_RID:08x}"
OWNER=f"0x{EFFECT:08x}"
TITLE="PlayerDeathEffect"
PREFIX_BYTES=32
PAYLOAD_BYTES=92
OWN_FIELDS=(
    (0x43ff,"cuphead","061241"),(0x4400,"mugman","061241"),(0x4401,"chalice","061241"),
    (0x4402,"parrySwitch","0612a828"),(0x4403,"explosionPrefab","0612a878"),(0x4404,"effect","061241"),
    (0x4405,"chaliceEffect","061241"),(0x4406,"playerId","0611ab20"),(0x4407,"spriteRenderer","061241"),
    (0x4408,"exiting","0602"),(0x4409,"playerInput","0612ab24"),(0x440a,"deathCount","0608"),
    (0x440b,"playerMode","0611ab40"),(0x440c,"OnPreReviveEvent","0612a74c"),(0x440d,"OnReviveEvent","0612a74c"),
)
LOCAL_REFS={
    0xa0a:"PlayerDeathParrySwitch",0xa1e:"LevelPlayerDeathEffect",0xac9:"PlayerInput",0x9d3:"OnReviveHandler"
}
EVENTS={PRE:("OnPreReviveEvent",84),REV:("OnReviveEvent",88)}


class DeathEffectLayoutError(ValueError):
    pass


def need(ok,tag):
    if not ok:
        raise DeathEffectLayoutError(tag)


def field_key(rid):
    return f"0x{(0x04000000|rid):08x}"


def canonical_effect_members(rows_):
    need(tuple(rows_)==OWN_FIELDS,"death_effect_ordered_instance_schema_unverified")
    return [(field_key(rid),name,bytes.fromhex(sig)) for rid,name,sig in rows_]


def checked_event_fields(layout):
    out={}
    for tok,(name,offset) in EVENTS.items():
        key=field_key(tok)
        f=layout.get("fields",{}).get(key,{})
        shape=layout.get("reference_slot_shapes",{}).get(key,{})
        need(f=={"owner":TITLE,"owner_token":OWNER,"symbol":TITLE+"::"+name,"signature_hex":"0612a74c",
                 "offset":offset,"object_size":PAYLOAD_BYTES} and
             shape=={"shape":"class","raw_type_token":f"0x{DELEGATE:08x}","width":4},
             "death_effect_revive_slot_layout_unverified")
        out[tok]={"name":name,"offset":offset,"width":4}
    need(layout.get("object_sizes",{}).get(OWNER)==PAYLOAD_BYTES and
         layout.get("inherited_prefixes",{}).get(OWNER)==BASE,
         "death_effect_revive_slot_owner_layout_unverified")
    return out


def layout_from_metadata(md,source_sha256):
    need(type(source_sha256) is str and len(source_sha256)==64 and
         sha256(bytes(md.game.__data__)).hexdigest()==source_sha256,"death_effect_source_digest_unverified")
    inherited=motor_layout(md,source_sha256)
    need(inherited["object_sizes"].get(BASE)==PREFIX_BYTES and BASE not in inherited["inherited_prefixes"],
         "death_effect_original_base_prefix_unverified")
    t=md.game.net.mdtables
    types,refs,raw_fields=(rows(t,k) for k in ("TypeDef","TypeRef","Field"))
    base,owner=(at(t,"TypeDef",rid) for rid in (BASE_RID,EFFECT&0xffffff))
    need(type_name(base)=="AbstractMonoBehaviour" and type_name(owner)==TITLE and not owner.Flags.tdAbstract
         and owner.Flags.tdAutoLayout and not owner.Flags.tdExplicitLayout and not owner.Flags.tdSequentialLayout
         and table_name(owner.Extends)=="TypeDef" and owner.Extends.row is base,"death_effect_original_owner_unverified")
    raw_ids={id(field):rid for rid,field in enumerate(raw_fields,1)}
    instance=[]
    last=0
    for edge in owner.FieldList:
        f=edge.row
        rid=raw_ids.get(id(f),0)
        need(rid>last,"death_effect_metadata_field_order_unverified")
        last=rid
        if f.Flags.fdStatic:
            continue
        need(not f.Flags.fdHasFieldRVA and not f.Flags.fdLiteral and not f.Flags.fdInitOnly,
             "death_effect_instance_field_flags_unverified")
        instance.append((rid,str(f.Name),blob(f.Signature).hex()))
    members=canonical_effect_members(instance)
    base_fields={k:v for k,v in inherited["fields"].items() if v["owner_token"]==BASE}
    base_members=[(k,v["symbol"].split("::",1)[1],bytes.fromhex(v["signature_hex"]))
                  for k,v in sorted(base_fields.items())]
    externals={}
    known={}
    inherited_refs={k:v for k,v in inherited["reference_slot_shapes"].items() if k in base_fields}
    inherited_tokens={ref["raw_type_token"] for ref in inherited_refs.values() if ref["shape"]=="class"}

    def resolve(coded):
        rid,tag=coded>>2,coded&3
        token=f"0x{((0x01000000 if tag==1 else 0x02000000)|rid):08x}"
        if token in inherited_tokens:
            name=inherited["ref_types"][token]
            known[token]=name
            if token in inherited["external_types"]:
                externals[token]=name
            return token
        if tag==1:
            need(rid==0x10 and type_name(at(t,"TypeRef",rid))=="UnityEngine.SpriteRenderer",
                 "death_effect_unverified_external_reference")
            rt,linked,scope=md.resolve_ref(t,at(t,"TypeRef",rid))
            need(scope=="UnityEngine.CoreModule" and linked is at(rt,"TypeDef",0xab),
                 "death_effect_wrong_sprite_renderer_scope")
            externals[token]="UnityEngine.SpriteRenderer"
            known[token]=externals[token]
            return token
        need(tag==0 and rid in LOCAL_REFS,"death_effect_unverified_direct_reference")
        row=at(t,"TypeDef",rid)
        name=LOCAL_REFS[rid]
        need(type_name(row)==name and type_name(row.Extends.row) not in ("System.ValueType","System.Enum"),
             "death_effect_wrong_direct_reference")
        if rid==0x9d3:
            need(table_name(row.Extends)=="TypeRef" and type_name(row.Extends.row)=="System.MulticastDelegate"
                 and row.Flags.tdSealed,"death_effect_unverified_revive_delegate")
            signed_clr(md,row.Extends.row,"System.MulticastDelegate")
        known[token]=name
        return token

    enums=set()
    def prove_enum(coded):
        if coded not in enums:
            if coded==PLAYER_MODE:
                prove_mode_enum(md,types)
            else:
                prove_local_enum_i4(md,types,coded)
            enums.add(coded)

    layout=assemble(((BASE,"AbstractMonoBehaviour",base_members),(OWNER,TITLE,members)),resolve,prove_enum)
    need(all(layout["fields"].get(k)==f for k,f in base_fields.items()) and
         all(layout["reference_slot_shapes"].get(k)==f for k,f in inherited_refs.items()) and
         layout["object_sizes"].get(BASE)==PREFIX_BYTES and {0x2b20,PLAYER_MODE}<=enums,
         "death_effect_canonical_inheritance_disagrees_with_motor")
    checked_event_fields(layout)
    known.update({BASE:"AbstractMonoBehaviour",OWNER:TITLE})
    layout.update(assembly=GAME,assembly_sha256=source_sha256,external_types=externals,ref_types=known,
                  engine_root_payload_prefix=0,covers_runtime_instantiation=False,
                  authoritative_component={"assembly":GAME,"assembly_sha256":source_sha256,
                      "abi":"cuphead-arm32-source-component-v1","namespace":"","class":TITLE,
                      "typedef_token":EFFECT,"instance_payload_bytes":PAYLOAD_BYTES,
                      "inherits_verified_engine_monobehaviour":True})
    return layout


def prove_player_revive_event_abi(md,game,mono_audit):
    events=prove_player_revive_events(md,game,mono_audit)
    digest=sha256(bytes(md.game.__data__)).hexdigest()
    layout=layout_from_metadata(md,digest)
    offsets=checked_event_fields(layout)
    return {**events,"covers_field_layout":True,"payload_bytes":PAYLOAD_BYTES,"assembly_sha256":digest,
            "field_abi":offsets,"covers_runtime_instantiation":False}
