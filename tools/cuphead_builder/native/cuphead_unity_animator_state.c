#include "cuphead_unity_animator_state.h"
#include "cuphead_unity_objects.h"
#include "cuphead_object_arena.h"

enum { PAYLOAD_BYTES = 12 };

uint32_t cup_u_animator_payload_bytes(void)
{
    return PAYLOAD_BYTES;
}

static int verified(const unsigned char *animator)
{
    return cup_rt_matches_payload(animator,CUP_NATIVE_ANIMATOR,PAYLOAD_BYTES)
        && cup_u_is_registered_component(animator,CUP_NATIVE_ANIMATOR);
}

static uint32_t get_le(const unsigned char *buf)
{
    uint32_t word = 0;
    for (unsigned i=0; i<4; ++i) word |= (uint32_t)buf[i] << (8u*i);
    return word;
}

static void put_le(unsigned char *buf, uint32_t word)
{
    for (unsigned i=0; i<4; ++i) buf[i] = (unsigned char)(word >> (8u*i));
}

int cup_u_publish_animator_settings(unsigned char *animator, const CupAnimatorSettings *settings)
{
    if (!settings || !verified(animator) || settings->enabled > 1 || settings->apply_root_motion > 1
        || settings->linear_velocity_blending > 1 || settings->has_transform_hierarchy > 1
        || settings->allow_constant_clip_sampling > 1)
        return 0;
    const uint32_t flags = 1u | (settings->enabled << 1) | (settings->apply_root_motion << 2)
        | (settings->linear_velocity_blending << 3) | (settings->has_transform_hierarchy << 4)
        | (settings->allow_constant_clip_sampling << 5);
    put_le(animator+4, settings->culling_mode_bits);
    put_le(animator+8, settings->update_mode_bits);
    put_le(animator, flags);
    return 1;
}

int cup_u_read_animator_settings(const unsigned char *animator, CupAnimatorSettings *settings)
{
    if (!settings || !verified(animator))
        return 0;
    const uint32_t flags = get_le(animator);
    if (!(flags & 1u) || flags & ~63u)
        return 0;
    settings->enabled = (flags >> 1) & 1u;
    settings->apply_root_motion = (flags >> 2) & 1u;
    settings->linear_velocity_blending = (flags >> 3) & 1u;
    settings->has_transform_hierarchy = (flags >> 4) & 1u;
    settings->allow_constant_clip_sampling = (flags >> 5) & 1u;
    settings->culling_mode_bits = get_le(animator+4);
    settings->update_mode_bits = get_le(animator+8);
    return 1;
}
