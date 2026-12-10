"""Private authored simple-mode SpriteRenderer appearance; no assets exported."""
from math import isfinite
import struct


class SpriteSourceError(ValueError):
    """Fixed messages only. Never describe a private serialized object."""


def _need(value):
    if not value:
        raise SpriteSourceError("unverified_sprite_renderer_appearance")


def appearance_words(fields):
    """Convert a decoded Unity typetree's exact appearance to the native ABI."""
    _need(isinstance(fields, dict))
    flags = tuple(fields.get(k) for k in ("m_Enabled", "m_FlipX", "m_FlipY"))
    _need(all(type(v) in (int, bool) and v in (0, 1) for v in flags))
    mode = fields.get("m_DrawMode")
    _need(type(mode) is int and mode == 0)
    layer, order = fields.get("m_SortingLayerID"), fields.get("m_SortingOrder")
    _need(type(layer) is int and -2**31 <= layer < 2**31)
    _need(type(order) is int and -32768 <= order <= 32767)
    rgba = fields.get("m_Color")
    _need(isinstance(rgba, dict) and set(rgba) == set("rgba"))
    values = tuple(rgba[k] for k in "rgba")
    _need(all(type(v) is float and isfinite(v) for v in values))
    try:
        data = struct.pack("<4f", *values)
    except (OverflowError, struct.error) as exc:
        raise SpriteSourceError("unverified_sprite_renderer_appearance") from exc
    _need(struct.unpack("<4f", data) == values)
    return (*map(int, flags), mode, layer & 0xffffffff, order & 0xffffffff, struct.unpack("<4I", data))


def verify_sprite_appearance_arm11(plan, compiler):
    """Round-trip original appearance in an isolated ARM11 prefab fixture."""
    try:
        from .cuphead_player_template_native import run_private_arm11
    except ImportError:
        from cuphead_player_template_native import run_private_arm11

    verified = []
    total = 0
    for owner in plan["owners"]:
        for component in owner["components"]:
            if component["identity"][2] != "SpriteRenderer":
                continue
            total += 1
            if "simple_sprite_appearance" not in component:
                continue
            words = component["simple_sprite_appearance"]
            _need(isinstance(words, (list, tuple)) and len(words) == 7
                  and isinstance(words[6], (list, tuple)) and len(words[6]) == 4)
            flags = (*words[:6], *words[6])
            _need(all(type(x) is int and 0 <= x < 2**32 for x in flags))
            _need(words[0] == component["enabled"])
            header = ",".join(f"0x{x:08x}u" for x in words[:6])
            rgba = ",".join(f"0x{x:08x}u" for x in words[6])
            verified.append(f"{{{header},{{{rgba}}}}}")
    if verified:
        source = r"""
#include "cuphead_prefab_materialize.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_sprite_state.h"

static _Alignas(8) unsigned char arena[16384];
static const CupSpriteRendererAppearance rows[] = { @rows@ };
static const CupPrefabOwnerSpec owner = {
    4u, UINT32_MAX, 1u, CUP_U_TRANSFORM_PLAIN, 0u,
    {{0,0,0},{0,0,0,0x3f800000u},{0x3f800000u,0x3f800000u,0x3f800000u}}
};

int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    const CupPrefabComponentSpec spec[] = {
        {0,CUP_NATIVE_TRANSFORM,4},{0,CUP_NATIVE_SPRITE_RENDERER,cup_u_sprite_renderer_payload_bytes()}
    };
    for (unsigned i=0; i<sizeof rows/sizeof rows[0]; ++i) {
        unsigned char *owners[1], *components[2];
        CupSpriteRendererAppearance got;
        const CupSpriteRendererAppearance *want=&rows[i];
        if (!cup_u_materialize_prefab_structure(cup_rt_generation(),&owner,1,spec,2,owners,components)
            || cup_u_read_sprite_renderer_appearance(components[1],&got)
            || !cup_u_publish_sprite_renderer_appearance(components[1],want)
            || !cup_u_read_sprite_renderer_appearance(components[1],&got)
            || got.enabled!=want->enabled || got.flip_x!=want->flip_x || got.flip_y!=want->flip_y
            || got.draw_mode!=want->draw_mode || got.sorting_order_bits!=want->sorting_order_bits
            || got.sorting_layer_id!=want->sorting_layer_id) return 2;
        for (unsigned channel=0; channel<4; ++channel)
            if (got.rgba[channel]!=want->rgba[channel]) return 3;
    }
    return 0;
}
""".replace("@rows@", ",".join(verified))
        run_private_arm11(source, compiler, extra_sources=(
            "cuphead_prefab_materialize.c", "cuphead_prefab_reference_boot.c",
            "cuphead_unity_sprite_state.c"))
    return {"total_renderer_rows": total,
            "verified_simple_appearance_rows": len(verified),
            "covers_asset_binding": False, "covers_rendering": False}
