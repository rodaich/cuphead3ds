#ifndef CUPHEAD_STAGE_AUDIO_PLAN_H
#define CUPHEAD_STAGE_AUDIO_PLAN_H
#include "cuphead_stage_audio_binding.h"

typedef struct {
    uint32_t owner_index,component_index,clip_entry,mixer_entry;
    CupAudioSourceAuthoredScalars scalars;
    const uint32_t *curve_words;
    uint32_t curve_word_count;
} CupStageAudioPlanRow;

typedef struct {
    uint32_t owner_count,component_count,source_count,asset_count,pcm_count;
    const CupStageAudioPlanRow *sources;
    /* One-based bank indices for AudioClip entries, zero for mixer entries.
     * Asset entry zero always means an authored null PPtr, not bank clip 0. */
    const uint32_t *asset_to_pcm;
} CupStageAudioRestorePlan;

extern const CupStageAudioRestorePlan cup_root_pack_audio_restore_plan;
extern const CupStageAudioRestorePlan cup_boot_noise_audio_restore_plan;

/* Map an exact clip entry to the private PCM bank. This is only a key
 * translation: it does not prove the file was opened or generate playback. */
int cup_stage_audio_pcm_index(const CupStageAudioRestorePlan *,uint32_t asset_entry,uint32_t *index);

/* Restore a complete private source plan onto the already materialized scene
 * handles. Resolver authenticates the real loaded clip/mixer identities.
 * On failure the owner must discard the generation, including any internal
 * packets/scalars already applied. No output snapshot is published unless
 * every row succeeds. This is not SceneLoader admission or sound playback. */
int cup_stage_audio_restore(const CupStageAudioRestorePlan *,uint32_t generation,
    unsigned char *const *owners,uint32_t owner_count,unsigned char *const *components,uint32_t component_count,
    CupResolveStageAudioAsset,void *context,CupStageAudioBinding *out,uint32_t out_count);
/* Connect exact already-authored source/curve handles to resolved assets.
 * All output rows publish together; no scalar, curve, or playback mutation. */
int cup_stage_audio_link_restored(const CupStageAudioRestorePlan *,uint32_t generation,
    unsigned char *const *owners,uint32_t owner_count,unsigned char *const *components,uint32_t component_count,
    unsigned char *const *packets,uint32_t packet_count,CupResolveStageAudioAsset,void *context,
    CupStageAudioBinding *out,uint32_t out_count);
#endif
