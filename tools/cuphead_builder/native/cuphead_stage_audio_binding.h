#ifndef CUPHEAD_STAGE_AUDIO_BINDING_H
#define CUPHEAD_STAGE_AUDIO_BINDING_H
#include "cuphead_unity_audio_source_state.h"

enum { CUP_STAGE_AUDIO_CLIP=1, CUP_STAGE_AUDIO_MIXER_GROUP=2 };
typedef struct { uint32_t generation, kind, entry, handle; } CupStageAudioAssetReceipt;
typedef int (*CupResolveStageAudioAsset)(void *,uint32_t,uint32_t,uint32_t,CupStageAudioAssetReceipt *);

typedef struct {
    uint32_t generation, component_index, clip_handle, mixer_handle;
    const unsigned char *owner, *source, *curve_packet;
} CupStageAudioBinding;

/* Publish one checked authored source. Scope-confirmed generated entries
 * are positive private manifest IDs (zero is explicit null). The resolver
 * must be synchronous, read-only, and use its current loaded-asset table.
 * No playback, mixing, or scene admission. Caller output is exclusive.
 */
int cup_u_stage_lookup_audio_assets(uint32_t generation,uint32_t clip_entry,uint32_t mixer_entry,
    CupResolveStageAudioAsset,void *context,uint32_t *clip_out,uint32_t *mixer_out);
int cup_u_stage_publish_audio(uint32_t generation,
    const unsigned char *owner,unsigned char *source,
    uint32_t actual_component_index,uint32_t authored_component_index,
    uint32_t clip_entry,uint32_t mixer_entry,
    const CupAudioSourceAuthoredScalars *,const unsigned char *curve_packet,
    CupResolveStageAudioAsset,void *context,CupStageAudioBinding *out);
#endif
