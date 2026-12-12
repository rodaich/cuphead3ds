#ifndef CUPHEAD_BOOT_NOISE_GROUPS_H
#define CUPHEAD_BOOT_NOISE_GROUPS_H

#include <stdint.h>

/* Serializer-order spans. No managed List<T> instance or lifecycle implied. */
#define CUP_BOOT_NOISE_GROUP_MAX_SOURCES 128u
#define CUP_BOOT_NOISE_GROUP_MAX_GROUPS 128u

typedef struct { uint32_t first, count; } CupBootNoiseSpan;
typedef struct {
    uint32_t audio_slot, no_loop, authored_mask, original_volume, was_just_played, is_faded_out;
} CupBootNoiseSourceRow;
typedef struct {
    CupBootNoiseSpan sources, key;
    uint32_t trigger, authored_mask, emission_slot, is_playing, activated_manually, is_faded_out, volume;
} CupBootNoiseGroupRow;
/* Group mask bits 0..4: emission, playing, activated, faded, volume.
 * Source mask bits 0..2: original volume, just played, faded.
 * A missing field is distinct from an explicitly serialized null/zero. */
typedef struct {
    CupBootNoiseSpan bgm, alternates, sounds, playlist;
    uint32_t channel, autoplay, autoplay_playlist, source_count, group_count, key_units;
    const CupBootNoiseSourceRow *sources;
    const CupBootNoiseGroupRow *groups;
    const uint16_t *keys;
} CupBootNoiseGroupPlan;

typedef struct {
    uint32_t generation;
    const CupBootNoiseGroupPlan *plan;
    unsigned char *manager;
    unsigned char *audio[CUP_BOOT_NOISE_GROUP_MAX_SOURCES];
    unsigned char *emission[CUP_BOOT_NOISE_GROUP_MAX_GROUPS];
} CupBootNoiseGroupBindings;

/* Private builder-generated entry. Takes the unmodified owner and component
 * vectors of one freshly materialized original AudioNoiseHandler instance.
 * Checks every live exact component and owning object before publishing
 * references into exclusive, disjoint, zero-initialized caller storage. No allocation. */
int cup_boot_noise_bind_group_plan(uint32_t, unsigned char *const *, uint32_t,
    unsigned char *const *, uint32_t, CupBootNoiseGroupBindings *);

typedef struct {
    uint32_t bytes,audio,original_volume,was_just_played,is_faded_out,no_loop;
} CupBootNoiseSourceLayout;
typedef struct {
    uint32_t generation,count;
    unsigned char *rows[CUP_BOOT_NOISE_GROUP_MAX_SOURCES];
} CupBootNoiseSourceObjects;

/* Private input must be a verified group binding and Source ABI. Authored
 * occurrences are separate CLR instances even if their audio refs alias.
 * Does not mutate the manager, allocate lists or run SoundGroup.Init. */
int cup_boot_noise_materialize_source_rows(const CupBootNoiseGroupBindings *,
    const CupBootNoiseSourceLayout *,CupBootNoiseSourceObjects *);
int cup_boot_noise_restore_source_rows(const CupBootNoiseGroupBindings *,CupBootNoiseSourceObjects *);
int cup_aot_boot_noise_sound_group_ctor(unsigned char *);
int cup_aot_boot_noise_manager_ctor(unsigned char *);

#endif
