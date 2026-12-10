"""Private Unity 2017 Animator authored settings, not playback or graph binding."""


class AnimatorSourceError(ValueError):
    """Fixed label only, without serialized identities or values."""


def _need(value):
    if not value:
        raise AnimatorSourceError("unverified_animator_authored_settings")


SERIALIZED_FIELDS = ("m_Enabled", "m_ApplyRootMotion", "m_LinearVelocityBlending",
                     "m_HasTransformHierarchy", "m_AllowConstantClipSamplingOptimization",
                     "m_CullingMode", "m_UpdateMode")


def animator_setting_words(fields):
    """Exact Unity 2017 typetree scalars. Keep the signed int mode bits opaque."""
    _need(isinstance(fields, dict))
    flags = tuple(fields.get(k) for k in SERIALIZED_FIELDS[:5])
    _need(all(type(v) in (bool,int) and v in (0,1) for v in flags))
    modes = tuple(fields.get(k) for k in SERIALIZED_FIELDS[5:])
    _need(all(type(v) is int and -2**31 <= v < 2**31 for v in modes))
    return (*map(int,flags),*(v & 0xffffffff for v in modes))


def verify_animator_settings_arm11(plan, compiler):
    """Materialize isolated ARM11 wrappers using only exact decoded source rows."""
    try:
        from .cuphead_player_template_native import run_private_arm11
    except ImportError:
        from cuphead_player_template_native import run_private_arm11

    rows = []
    total = 0
    for owner in plan["owners"]:
        for component in owner["components"]:
            if component["identity"][2] != "Animator":
                continue
            total += 1
            fields = component.get("private_animator_settings")
            if fields is None:
                continue
            _need(isinstance(fields,(tuple,list)) and len(fields)==7
                  and all(type(v) is int and 0 <= v <= (1 if i<5 else 0xffffffff)
                          for i,v in enumerate(fields)) and fields[0]==component["enabled"])
            rows.append("{" + ",".join(f"0x{v:08x}u" for v in fields) + "}")
    if rows:
        source = r"""
#include "cuphead_prefab_materialize.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_animator_state.h"

static _Alignas(8) unsigned char arena[16384];
static const CupAnimatorSettings rows[] = { @rows@ };
static const CupPrefabOwnerSpec owner = {
    4u, UINT32_MAX, 1u, CUP_U_TRANSFORM_PLAIN, 0u,
    {{0,0,0},{0,0,0,0x3f800000u},{0x3f800000u,0x3f800000u,0x3f800000u}}
};

int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    const CupPrefabComponentSpec spec[] = {
        {0,CUP_NATIVE_TRANSFORM,4},{0,CUP_NATIVE_ANIMATOR,cup_u_animator_payload_bytes()}
    };
    for (unsigned i=0; i<sizeof rows/sizeof rows[0]; ++i) {
        unsigned char *owners[1], *components[2];
        CupAnimatorSettings got;
        const CupAnimatorSettings *want=&rows[i];
        if (!cup_u_materialize_prefab_structure(cup_rt_generation(),&owner,1,spec,2,owners,components)
            || cup_u_read_animator_settings(components[1],&got)
            || !cup_u_publish_animator_settings(components[1],want)
            || !cup_u_read_animator_settings(components[1],&got)
            || got.enabled!=want->enabled || got.apply_root_motion!=want->apply_root_motion
            || got.linear_velocity_blending!=want->linear_velocity_blending
            || got.has_transform_hierarchy!=want->has_transform_hierarchy
            || got.allow_constant_clip_sampling!=want->allow_constant_clip_sampling
            || got.culling_mode_bits!=want->culling_mode_bits || got.update_mode_bits!=want->update_mode_bits)
            return 2;
    }
    return 0;
}
""".replace("@rows@", ",".join(rows))
        run_private_arm11(source,compiler,extra_sources=("cuphead_prefab_materialize.c",
            "cuphead_prefab_reference_boot.c","cuphead_unity_animator_state.c"))
    return {"total_animator_rows":total,"verified_authored_settings_rows":len(rows),
            "covers_controller_binding":False,"covers_playback":False}
