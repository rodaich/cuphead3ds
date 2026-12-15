#include "cuphead_opening_grain_source.h"
#include "cuphead_first_start_fx.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"

#define PAYLOAD 96u

static int vacant(const unsigned char *object,const CupOpeningGrainSource *source)
{
    if (!cup_rt_matches_payload(object,CUP_START_FX_COMPONENT,PAYLOAD) ||
        !cup_u_is_registered_component(object,CUP_START_FX_COMPONENT)) return 0;
    const unsigned char *p=object+source->shader_slot;
    return !(p[0]|p[1]|p[2]|p[3]);
}

static void put(unsigned char *p,uint32_t word)
{
    for (uint32_t i=0;i<4;++i) p[i]=(unsigned char)(word>>(i*8u));
}

int cup_opening_grain_hydrate(uint32_t generation,unsigned char *effect,const CupOpeningGrainSource *s,
                             CupOpeningShaderResolve resolve,void *context)
{
    if (!generation || generation!=cup_rt_generation() || !s || !resolve ||
        (s->shader_slot&3u) || s->shader_slot>PAYLOAD-4u || s->animated_slot>=PAYLOAD ||
        s->animated>1u || (s->animated_slot&~3u)==s->shader_slot || !vacant(effect,s)) return 0;
    for (uint32_t i=0;i<CUP_OPENING_GRAIN_WORDS;++i) {
        const uint32_t slot=s->slots[i];
        if ((slot&3u) || slot>PAYLOAD-4u || slot==s->shader_slot ||
            slot==(s->animated_slot&~3u) ||
            (i!=1u && (s->words[i]&0x7f800000u)==0x7f800000u)) return 0;
        for (uint32_t j=0;j<i;++j) if (slot==s->slots[j]) return 0;
    }
    unsigned char *asset=0;
    if (resolve(context,generation,s->shader_key,&asset)!=1 ||
        generation!=cup_rt_generation() || !vacant(effect,s) ||
        !cup_rt_matches_payload(asset,CUP_U_OPENING_SHADER_ASSET,CUP_OPENING_SHADER_KEY_BYTES)) return 0;
    for (uint32_t i=0;i<CUP_OPENING_SHADER_KEY_BYTES;++i)
        if (asset[i]!=s->shader_key[i]) return 0;
    /* No Unity lifecycle dispatch here. OnEnable must run only after all
       authored fields and references have been restored. */
    if (!cup_rt_store_ref(effect+s->shader_slot,asset,CUP_U_OPENING_SHADER_ASSET)) return 0;
    for (uint32_t i=0;i<CUP_OPENING_GRAIN_WORDS;++i) put(effect+s->slots[i],s->words[i]);
    effect[s->animated_slot]=s->animated;
    return 1;
}
