#include "cuphead_stage_audio_binding.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_audio_curves.h"
#include "cuphead_unity_objects.h"

static int busy;

static int matches(const unsigned char *owner,const unsigned char *source,const unsigned char *packet)
{
    unsigned char *seen=0;
    uint32_t first;
    return owner && cup_u_is_registered_component(source,CUP_NATIVE_AUDIO_SOURCE) &&
        cup_u_read_component_gameobject(source,&seen) && owner==seen &&
        cup_u_read_audio_curve_packet_word(source,packet,0,&first);
}

static int bind_asset(uint32_t generation,uint32_t kind,uint32_t entry,
                      CupResolveStageAudioAsset resolve,void *ctx,uint32_t *handle)
{
    if (!entry) {
        *handle=0;
        return 1;
    }
    CupStageAudioAssetReceipt result={0,0,0,0};
    if (!resolve || !resolve(ctx,generation,kind,entry,&result) ||
        result.generation!=generation || result.kind!=kind || result.entry!=entry || !result.handle)
        return 0;
    *handle=result.handle;
    return 1;
}

int cup_u_stage_lookup_audio_assets(uint32_t generation,uint32_t clip_entry,uint32_t mixer_entry,
    CupResolveStageAudioAsset resolve,void *context,uint32_t *clip_out,uint32_t *mixer_out)
{
    if (busy || !generation || generation!=cup_rt_generation() || !clip_out || !mixer_out || clip_out==mixer_out)
        return 0;
    const uint32_t checkpoint=cup_rt_allocation_checkpoint();
    uint32_t clip,mixer;
    busy=1;
    const int ok=bind_asset(generation,CUP_STAGE_AUDIO_CLIP,clip_entry,resolve,context,&clip) &&
        generation==cup_rt_generation() && checkpoint==cup_rt_allocation_checkpoint() &&
        bind_asset(generation,CUP_STAGE_AUDIO_MIXER_GROUP,mixer_entry,resolve,context,&mixer);
    busy=0;
    if (!ok || generation!=cup_rt_generation() || checkpoint!=cup_rt_allocation_checkpoint())
        return 0;
    *clip_out=clip; *mixer_out=mixer;
    return 1;
}

int cup_u_stage_publish_audio(uint32_t generation,
    const unsigned char *owner,unsigned char *source,
    uint32_t actual_component_index,uint32_t authored_component_index,
    uint32_t clip_entry,uint32_t mixer_entry,
    const CupAudioSourceAuthoredScalars *authored,const unsigned char *curve_packet,
    CupResolveStageAudioAsset resolve,void *context,CupStageAudioBinding *out)
{
    CupAudioSourceAuthoredScalars existing;
    if (busy || !generation || generation!=cup_rt_generation() || !out || !authored ||
        out->generation==generation || actual_component_index!=authored_component_index ||
        !matches(owner,source,curve_packet) || cup_u_read_audio_source_scalars(source,&existing))
        return 0;
    uint32_t clip,mixer;
    if (!cup_u_stage_lookup_audio_assets(generation,clip_entry,mixer_entry,resolve,context,&clip,&mixer) ||
        out->generation==generation || !matches(owner,source,curve_packet) ||
        cup_u_read_audio_source_scalars(source,&existing) ||
        !cup_u_publish_audio_source_scalars(source,authored))
        return 0;
    out->component_index=actual_component_index;
    out->clip_handle=clip;
    out->mixer_handle=mixer;
    out->owner=owner;
    out->source=source;
    out->curve_packet=curve_packet;
    out->generation=generation;
    return 1;
}
