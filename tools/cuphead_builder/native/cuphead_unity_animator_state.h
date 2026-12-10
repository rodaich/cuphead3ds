#ifndef CUPHEAD_UNITY_ANIMATOR_STATE_H
#define CUPHEAD_UNITY_ANIMATOR_STATE_H
#include <stdint.h>

#define CUP_NATIVE_ANIMATOR UINT32_C(0x02fffff5)

typedef struct {
    uint32_t enabled, apply_root_motion, linear_velocity_blending;
    uint32_t has_transform_hierarchy, allow_constant_clip_sampling;
    uint32_t culling_mode_bits, update_mode_bits;
} CupAnimatorSettings;

/* These are authored settings only. The mode words are opaque signed int32
 * encodings, not a claim that those modes (or root motion) are implemented.
 * The runtime controller and avatar are still separate unresolved references. */
uint32_t cup_u_animator_payload_bytes(void);
int cup_u_publish_animator_settings(unsigned char *animator, const CupAnimatorSettings *settings);
int cup_u_read_animator_settings(const unsigned char *animator, CupAnimatorSettings *settings);
#endif
