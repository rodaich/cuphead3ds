#include "cuphead_stage_audio_plan.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_audio_curves.h"

#define MAX_SOURCES 64u
#define MAX_ASSETS 128u

static int valid(const CupStageAudioRestorePlan *p)
{
    return p && p->sources && p->asset_to_pcm && p->source_count && p->source_count<=MAX_SOURCES &&
        p->asset_count && p->asset_count<=MAX_ASSETS && p->pcm_count<=p->asset_count;
}

int cup_stage_audio_pcm_index(const CupStageAudioRestorePlan *p,uint32_t entry,uint32_t *index)
{
    if (!valid(p) || !index || !entry || entry>p->asset_count)
        return 0;
    uint32_t mapped=p->asset_to_pcm[entry-1u];
    if (!mapped || mapped>p->pcm_count)
        return 0;
    *index=mapped-1u;
    return 1;
}

int cup_stage_audio_restore(const CupStageAudioRestorePlan *p,uint32_t generation,
    unsigned char *const *owners,uint32_t owner_count,unsigned char *const *components,uint32_t component_count,
    CupResolveStageAudioAsset resolve,void *context,CupStageAudioBinding *out,uint32_t out_count)
{
    if (!valid(p) || !generation || generation!=cup_rt_generation() || !owners || !components || !out ||
        owner_count!=p->owner_count || component_count!=p->component_count || out_count!=p->source_count)
        return 0;
    for (uint32_t i=0;i<p->source_count;++i) {
        const CupStageAudioPlanRow *r=&p->sources[i];
        CupAudioSourceAuthoredScalars existing;
        unsigned char *owner=0;
        uint32_t pcm;
        if (r->owner_index>=owner_count || r->component_index>=component_count ||
            (i && r->component_index<=p->sources[i-1].component_index) ||
            !r->curve_words || r->curve_word_count<16u || r->curve_word_count>16u+16u*CUP_AUDIO_CURVE_MAX_KEYS ||
            r->clip_entry>p->asset_count || r->mixer_entry>p->asset_count ||
            (r->clip_entry && !cup_stage_audio_pcm_index(p,r->clip_entry,&pcm)) ||
            (r->mixer_entry && p->asset_to_pcm[r->mixer_entry-1u]) ||
            ((r->clip_entry || r->mixer_entry) && !resolve) ||
            !cup_u_is_registered_component(components[r->component_index],CUP_NATIVE_AUDIO_SOURCE) ||
            !cup_u_read_component_gameobject(components[r->component_index],&owner) ||
            owner!=owners[r->owner_index] ||
            cup_u_read_audio_source_scalars(components[r->component_index],&existing))
            return 0;
        for (uint32_t j=0;j<i;++j)
            if (components[r->component_index]==components[p->sources[j].component_index])
                return 0;
    }
    CupStageAudioBinding pending[MAX_SOURCES];
    for (uint32_t i=0;i<p->source_count;++i) {
        const CupStageAudioPlanRow *r=&p->sources[i];
        unsigned char *packet=0,*source=components[r->component_index];
        pending[i].generation=0;
        if (generation!=cup_rt_generation() ||
            !cup_u_materialize_audio_curve_packet(source,r->curve_words,r->curve_word_count,&packet) ||
            !cup_u_stage_publish_audio(generation,owners[r->owner_index],source,r->component_index,
                 r->component_index,r->clip_entry,r->mixer_entry,&r->scalars,packet,resolve,context,pending+i))
            return 0;
    }
    for (uint32_t i=0;i<p->source_count;++i) {
        out[i].component_index=pending[i].component_index;
        out[i].clip_handle=pending[i].clip_handle;out[i].mixer_handle=pending[i].mixer_handle;
        out[i].owner=pending[i].owner;out[i].source=pending[i].source;out[i].curve_packet=pending[i].curve_packet;
        out[i].generation=pending[i].generation;
    }
    return 1;
}
