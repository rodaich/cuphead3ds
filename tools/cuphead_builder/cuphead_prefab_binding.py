"""Private source-checked prefab structure rows for the ARM32 materializer.

Registry and layout arguments come from trusted runtime/build metadata, never
from serialized assets. Binding prepares every row or raises without allocating.
It does not yet publish names, apply field fixups, or run Unity callbacks.
"""
from dataclasses import dataclass, field
import re

try:
    from .cuphead_playerinput_layout import ABI as PLAYER_INPUT_ABI
except ImportError:
    from cuphead_playerinput_layout import ABI as PLAYER_INPUT_ABI

GAMEOBJECT = 0x02fffff9
TRANSFORM = 0x02fffffe
ENGINE_TAGS = {
    "GameObject": GAMEOBJECT,
    "Transform": TRANSFORM,
    "RectTransform": TRANSFORM,  # Distinct kind carried by the owner row.
    "BoxCollider2D": 0x02fffffc,
    "Rigidbody2D": 0x02fffff7,
    "SpriteRenderer": 0x02fffff6,
    "Animator": 0x02fffff5,
    "AudioSource": 0x02ffffef,  # Cold native wrapper; authored assets are restored separately.
    "AudioListener": 0x02fffff0,
    "Camera": 0x02fffff1,
    "Canvas": 0x02ffffe9,
    "CanvasRenderer": 0x02ffffea,
    "CanvasGroup": 0x02ffffeb,
    "GUILayer": 0x02ffffec,
    "FlareLayer": 0x02ffffed,
}
# Original managed TypeDef identities already established by the local audit;
# they are cross-checks, not fallback allocations or guessed payload sizes.
ROOT_ROLE_TOKENS = {
    "LevelPlayerAnimationController": 0x02000a11,
    "LevelPlayerColliderManager": 0x02000a19,
    "LevelPlayerController": 0x02000a1d,
    "LevelPlayerMotor": 0x02000a1f,
    "LevelPlayerWeaponManager": 0x02000a39,
    "PlayerCameraController": 0x02000ac3,
    "PlayerInput": 0x02000ac9,
    "PlayerStatsManager": 0x02000ad3,
}
SCOPED_PLAYER_TOKENS = {
    **ROOT_ROLE_TOKENS,
    "PlayerRecolorHandler": 0x02000ad2,
    "LevelPlayerShadow": 0x02000a38,
    "LevelPlayerParryAnimator": 0x02000a34,
    "PlayerScreenEffectController": 0x02000a42,
    "DamageReceiverChild": 0x02000af5,
    "AnimatableSortingOrder": 0x02000b0c,
}
UINT32_MAX = 0xffffffff
BATCH_LIMIT = 256
POSE_KEYS = ("m_LocalPosition", "m_LocalRotation", "m_LocalScale")


class PrefabBindingError(ValueError):
    """Contains only fixed diagnostic labels, not serialized source identities."""


def need(condition, reason):
    if not condition:
        raise PrefabBindingError(reason)


def size_ok(v):
    return type(v) is int and 0 < v <= UINT32_MAX - 15


def scoped_identity(value, kinds=None):
    need(isinstance(value,(tuple,list)) and len(value)==3, "prefab_binding_bad_identity")
    file, path, kind = value
    need(isinstance(file,str) and file and type(path) is int
         and -(1<<63) <= path < (1<<63) and path!=0
         and isinstance(kind,str) and kind and (kinds is None or kind in kinds),
         "prefab_binding_bad_identity")
    return file,path,kind


@dataclass(frozen=True)
class BoundPrefabStructure:
    # Tuples in exact native declaration order, passed to the launcher as a batch.
    owners: tuple
    components: tuple
    # Private-only indexes for the source reference and lifecycle stages.
    owner_identities: tuple = field(repr=False)
    component_identities: tuple = field(repr=False)
    component_enabled: tuple = field(repr=False)


def managed_layout_index(layouts, assembly_sha256):
    """Admit only the currently verified production managed ABI and exact TypeDef."""
    need(isinstance(assembly_sha256,str) and re.fullmatch(r"[0-9a-f]{64}",assembly_sha256),
         "prefab_binding_bad_assembly_digest")
    need(isinstance(layouts,(tuple,list)), "prefab_binding_bad_layout")
    verified={}
    for layout in layouts:
        need(isinstance(layout,dict) and layout.get("abi")==PLAYER_INPUT_ABI
             and layout.get("assembly")=="Assembly-CSharp.dll"
             and layout.get("assembly_sha256")==assembly_sha256
             and layout.get("engine_root_payload_prefix")==0
             and isinstance(layout.get("object_sizes"),dict)
             and isinstance(layout.get("ref_types"),dict)
             and layout["ref_types"].get("0x02000ac9")=="PlayerInput",
             "prefab_binding_bad_layout")
        size=layout["object_sizes"].get("0x02000ac9")
        key=("Assembly-CSharp.dll","","PlayerInput")
        need(size_ok(size) and key not in verified,"prefab_binding_bad_layout")
        verified[key]=(0x02000ac9,size)
    return verified


def register_authoritative_components(registry, assembly_sha256, verified):
    """Read explicit trusted compiler enrollment, never derive it from the plan.

    The upstream compiler/loader is responsible for proving exact CLR class
    inheritance and the instance payload (all inherited fields included).
    Requiring both source digest and a unique TypeDef prevents cross-assembly
    token reuse; source kind and MonoScript scope are checked separately.
    """
    need(isinstance(registry,(tuple,list)), "prefab_binding_bad_managed_registry")
    tags={tag for tag,_ in verified.values()}
    for row in registry:
        need(isinstance(row,dict) and row.get("assembly")=="Assembly-CSharp.dll"
             and row.get("assembly_sha256")==assembly_sha256
             and row.get("abi")=="cuphead-arm32-source-component-v1"
             and row.get("inherits_verified_engine_monobehaviour") is True,
             "prefab_binding_bad_managed_registry")
        token, namespace, name, size=(row.get(k) for k in
            ("typedef_token","namespace","class","instance_payload_bytes"))
        need(type(token) is int and 0x02000000<token<0x02b00000
             and isinstance(namespace,str) and isinstance(name,str) and bool(name) and size_ok(size),
             "prefab_binding_bad_managed_registry")
        key=("Assembly-CSharp.dll",namespace,name)
        need(key not in verified and token not in tags,"prefab_binding_duplicate_managed_layout")
        need(namespace or name not in SCOPED_PLAYER_TOKENS or token==SCOPED_PLAYER_TOKENS[name],
             "prefab_binding_wrong_role_typedef")
        verified[key]=(token,size)
        tags.add(token)


def bind_player_prefab(plan, *, engine_sizes, managed_layouts, assembly_sha256,
                       authoritative_components=()):
    """Return local native batch data; reject any wrapper without a verified ABI.

    Native service payload sizes are explicit to avoid treating current opaque
    fixture sizes as production. Source MonoScript's assembly, namespace and
    class must match the exact assembly-scoped native AOT TypeDef contract.
    """
    need(isinstance(plan,dict) and plan.get("status")=="verified_original_player_template_structure"
         and plan.get("covers_runtime_instantiation") is False
         and plan.get("covers_reference_materialization") is False,
         "prefab_binding_unverified_structure")
    need(isinstance(engine_sizes,dict) and set(engine_sizes)<=set(ENGINE_TAGS)
         and all(size_ok(size) for size in engine_sizes.values()),
         "prefab_binding_bad_engine_registry")
    managed=managed_layout_index(managed_layouts,assembly_sha256)
    register_authoritative_components(authoritative_components,assembly_sha256,managed)
    src=plan.get("owners")
    need(isinstance(src,list) and 0<len(src)<=BATCH_LIMIT//2,
         "prefab_binding_owner_capacity")
    need(all(isinstance(row,dict) and isinstance(row.get("components"),list) for row in src)
         and len(src)+sum(len(row["components"]) for row in src)<=BATCH_LIMIT,
         "prefab_binding_component_capacity")
    owners, components, owner_ids, component_ids, enabled = [], [], [], [], []
    seen, parents = set(), {}
    controller=scoped_identity(plan.get("source_controller"),{"MonoBehaviour"})
    known_controller=False

    def engine(kind):
        need(kind in engine_sizes and kind in ENGINE_TAGS,"prefab_binding_unmapped_engine_type")
        return ENGINE_TAGS[kind],engine_sizes[kind]

    def fresh(identity):
        # A serialized identity is (file,path), regardless of a claimed type.
        need(identity[:2] not in seen,"prefab_binding_duplicate_identity")
        seen.add(identity[:2])

    for i,row in enumerate(src):
        owner=scoped_identity(row.get("owner"),{"GameObject"})
        transform=scoped_identity(row.get("transform"),{"Transform","RectTransform"})
        parent=row.get("parent_transform")
        need((i==0 and parent is None) or
             (i>0 and parent is not None and scoped_identity(parent,{"Transform","RectTransform"}) in parents),
             "prefab_binding_parent_order")
        parent_index=UINT32_MAX if parent is None else parents[tuple(parent)]
        active, layer = row.get("active_self"),row.get("layer")
        need(type(active) is int and active in (0,1) and type(layer) is int and 0<=layer<32,
             "prefab_binding_bad_owner_state")
        raw_pose=row.get("local_pose_words")
        need(isinstance(raw_pose,dict) and set(raw_pose)==set(POSE_KEYS),"prefab_binding_bad_pose")
        pose=tuple(raw_pose.get(k) for k in POSE_KEYS)
        need(all(isinstance(v,(tuple,list)) and len(v)==n and
                 all(type(x) is int and 0<=x<=UINT32_MAX and (x&0x7f800000)!=0x7f800000 for x in v)
                 for v,n in zip(pose,(3,4,3))) and any(x&0x7fffffff for x in pose[1]),
             "prefab_binding_bad_pose")
        fresh(owner)
        parent_kind=1 if transform[2]=="Transform" else 2
        owners.append((engine("GameObject")[1],parent_index,active,parent_kind,layer,
                       tuple(tuple(words) for words in pose)))
        owner_ids.append(owner)
        transforms=0
        for j,component in enumerate(row["components"]):
            need(isinstance(component,dict) and type(component.get("ordinal")) is int
                 and component["ordinal"]==j and component.get("metadata_status") in
                 ("decoded","script_generated","script_header"),"prefab_binding_component_order")
            cid=scoped_identity(component.get("identity"))
            fresh(cid)
            kind=cid[2]
            script=component.get("script")
            flag=component.get("enabled")
            need(flag is None or type(flag) is int and flag in (0,1),"prefab_binding_bad_enabled_state")
            if kind=="MonoBehaviour":
                need(flag is not None and isinstance(script,(tuple,list)) and len(script)==4
                     and all(isinstance(v,str) for v in script[:3]),
                     "prefab_binding_bad_script_provenance")
                scoped_identity(script[3],{"MonoScript"})
                assembly,namespace,name=script[:3]
                if assembly=="Assembly-CSharp":
                    assembly="Assembly-CSharp.dll"
                key=(assembly,namespace,name)
                if cid==controller:
                    need(i==0 and key==("Assembly-CSharp.dll","","LevelPlayerController"),
                         "prefab_binding_wrong_controller")
                    known_controller=True
                need(key in managed,"prefab_binding_unmapped_managed_type")
                tag,size=managed[key]
            else:
                need(script is None and kind!="GameObject","prefab_binding_component_type")
                tag,size=engine(kind)
                if tag==TRANSFORM:
                    need(cid==transform,"prefab_binding_wrong_transform")
                    transforms+=1
            components.append((i,tag,size))
            component_ids.append(cid)
            enabled.append(flag)
        need(transforms==1,"prefab_binding_wrong_transform")
        parents[transform]=i
    need(known_controller,"prefab_binding_wrong_controller")
    return BoundPrefabStructure(tuple(owners),tuple(components),tuple(owner_ids),tuple(component_ids),tuple(enabled))
