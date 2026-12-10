"""Compose private, original-DLL player ABI evidence for prefab enrollment.

Only the ten proved managed types are supplied here. The native GameObject
and component service sizes must come from the runtime's explicit registry.
No serialized row can add its own type or supply a managed allocation size.
"""
from dataclasses import dataclass, field
import re

try:
    from .cuphead_collision_layout import Metadata
    from .cuphead_player_animation_layout import layout_from_metadata as animation_layout
    from .cuphead_player_controller_layout import layout_from_metadata as controller_layout
    from .cuphead_player_manager_layout import COLLIDER, WEAPON, layout_from_metadata as manager_layout
    from .cuphead_player_motor_layout import layout_from_metadata as motor_layout
    from .cuphead_player_nested_layout import RECOLOR, SHADOW, layout_from_metadata as nested_layout
    from .cuphead_player_support_layout import CAMERA, STATS, layout_from_metadata as support_layout
    from .cuphead_playerinput_layout import ABI as INPUT_ABI, playerinput_layout_from_metadata as input_layout
    from .cuphead_prefab_binding import bind_player_prefab, PrefabBindingError, register_authoritative_components
except ImportError:
    from cuphead_collision_layout import Metadata
    from cuphead_player_animation_layout import layout_from_metadata as animation_layout
    from cuphead_player_controller_layout import layout_from_metadata as controller_layout
    from cuphead_player_manager_layout import COLLIDER, WEAPON, layout_from_metadata as manager_layout
    from cuphead_player_motor_layout import layout_from_metadata as motor_layout
    from cuphead_player_nested_layout import RECOLOR, SHADOW, layout_from_metadata as nested_layout
    from cuphead_player_support_layout import CAMERA, STATS, layout_from_metadata as support_layout
    from cuphead_playerinput_layout import ABI as INPUT_ABI, playerinput_layout_from_metadata as input_layout
    from cuphead_prefab_binding import bind_player_prefab, PrefabBindingError, register_authoritative_components
from pathlib import Path


ASSEMBLY = "Assembly-CSharp.dll"
IDENTITIES = ("0x02000a1d", "0x02000a1f", "0x02000ac9", "0x02000a11", COLLIDER, WEAPON, CAMERA, STATS, RECOLOR, SHADOW)
NAMES = ("LevelPlayerController", "LevelPlayerMotor", "PlayerInput", "LevelPlayerAnimationController",
         "LevelPlayerColliderManager", "LevelPlayerWeaponManager", "PlayerCameraController", "PlayerStatsManager",
         "PlayerRecolorHandler", "LevelPlayerShadow")
MAPS = ("object_sizes", "inherited_prefixes", "fields", "reference_slot_shapes")


@dataclass(frozen=True)
class OriginalPlayerRegistry:
    assembly_sha256: str
    controller: dict = field(repr=False)
    motor: dict = field(repr=False)
    player_input: dict = field(repr=False)
    animation: dict = field(repr=False)
    collider_manager: dict = field(repr=False)
    weapon_manager: dict = field(repr=False)
    camera: dict = field(repr=False)
    stats: dict = field(repr=False)
    recolor: dict = field(repr=False)
    shadow: dict = field(repr=False)

    @property
    def layouts(self):
        return (self.controller, self.motor, self.player_input, self.animation,
                self.collider_manager, self.weapon_manager, self.camera, self.stats, self.recolor, self.shadow)

    @property
    def capabilities(self):
        return tuple(layout["authoritative_component"]
                     for token,layout in zip(IDENTITIES,self.layouts) if token != IDENTITIES[2])


def require(ok, reason):
    if not ok:
        raise PrefabBindingError(reason)


def compose_player_registry(original_dll, digest):
    """Authenticate all ten payloads against a single raw Metadata handle."""
    path = Path(original_dll)
    require(isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest),
            "prefab_registry_bad_digest")
    require(path.name == ASSEMBLY and path.is_file() and not path.is_symlink(),
            "prefab_registry_unsafe_input")
    meta = None
    try:
        try:
            meta = Metadata(path)
        except Exception:
            raise PrefabBindingError("prefab_registry_original_metadata_unavailable") from None
        layouts = []
        for prove, label in (
            (controller_layout, "prefab_registry_original_controller_abi_unverified"),
            (motor_layout, "prefab_registry_original_motor_abi_unverified"),
            (input_layout, "prefab_registry_original_input_abi_unverified"),
            (animation_layout, "prefab_registry_original_animation_abi_unverified"),
            (lambda md,digest: manager_layout(md,digest,COLLIDER),
             "prefab_registry_original_collider_manager_abi_unverified"),
            (lambda md,digest: manager_layout(md,digest,WEAPON),
             "prefab_registry_original_weapon_manager_abi_unverified"),
            (lambda md,digest: support_layout(md,digest,CAMERA),
             "prefab_registry_original_camera_abi_unverified"),
            (lambda md,digest: support_layout(md,digest,STATS),
             "prefab_registry_original_stats_abi_unverified"),
            (lambda md,digest: nested_layout(md,digest,RECOLOR),
             "prefab_registry_original_recolor_abi_unverified"),
            (lambda md,digest: nested_layout(md,digest,SHADOW),
             "prefab_registry_original_shadow_abi_unverified"),
        ):
            try:
                layouts.append(prove(meta, digest))
            except Exception:
                raise PrefabBindingError(label) from None
    finally:
        if meta is not None:
            meta.close()

    common = {label: {} for label in MAPS}
    for layout, token, name in zip(layouts, IDENTITIES, NAMES):
        require(isinstance(layout, dict) and layout.get("assembly") == ASSEMBLY
                and layout.get("assembly_sha256") == digest
                and type(layout.get("engine_root_payload_prefix")) is int
                and layout["engine_root_payload_prefix"] == 0
                and layout.get("covers_runtime_instantiation") is False
                and isinstance(layout.get("ref_types"), dict)
                and layout["ref_types"].get(token) == name
                and all(isinstance(layout.get(label), dict) for label in MAPS),
                "prefab_registry_bad_layout")
        size = layout["object_sizes"].get(token)
        require(type(size) is int and 0 < size <= 65532 and not (size & 3),
                "prefab_registry_bad_layout")
        for label, known in common.items():
            for key, value in layout[label].items():
                require(key not in known or known[key] == value,
                        "prefab_registry_conflicting_inheritance")
                known[key] = value
        if name == "PlayerInput":
            require(layout.get("abi") == INPUT_ABI, "prefab_registry_bad_layout")
        else:
            cap = layout.get("authoritative_component")
            require(isinstance(cap, dict) and cap.get("typedef_token") == int(token, 16)
                    and cap.get("namespace") == "" and cap.get("class") == name
                    and cap.get("instance_payload_bytes") == size,
                    "prefab_registry_bad_component")
    registry = OriginalPlayerRegistry(digest,*layouts)
    register_authoritative_components(registry.capabilities, digest, {})
    return registry


def bind_with_original_player_registry(plan, original_dll, digest, *, engine_sizes,
                                       other_verified_components=()):
    """Source-authenticate the registry and bind the whole prefab or refuse.

    Other types can be enrolled only via explicit, independently verified
    component capabilities. Missing native services or missing managed layouts
    prevent any bound result; this is not a partial clone API.
    """
    registry = compose_player_registry(original_dll, digest)
    require(isinstance(other_verified_components, (tuple, list)), "prefab_registry_bad_components")
    return bind_player_prefab(
        plan, engine_sizes=engine_sizes, managed_layouts=(registry.player_input,),
        assembly_sha256=digest,
        authoritative_components=(*registry.capabilities,*other_verified_components))
