#include "cuphead_opening_blur_source.h"
#include "cuphead_start_fx_initialize.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"

static int fresh(uint32_t g,const unsigned char *blur)
{
    if (!g || g!=cup_rt_generation() ||
        !cup_rt_matches_payload(blur,CUP_OPENING_BLUR_GAMMA,20u) ||
        !cup_u_is_registered_component(blur,CUP_OPENING_BLUR_GAMMA)) return 0;
    for (unsigned i=4;i<20;++i) if (blur[i]) return 0;
    return 1;
}

int cup_opening_blur_hydrate(uint32_t g,unsigned char *blur,const CupOpeningBlurSource *data,
                            CupOpeningShaderResolve resolve,void *ctx)
{
    if (!data || !resolve || (data->blur_size&0x7f800000u)==0x7f800000u ||
        !fresh(g,blur)) return 0;
    unsigned char *shader=0;
    if (resolve(ctx,g,data->shader_key,&shader)!=1 || !fresh(g,blur) ||
        !cup_rt_matches_payload(shader,CUP_U_OPENING_SHADER_ASSET,32u)) return 0;
    uint8_t any=0;
    for (unsigned i=0;i<CUP_OPENING_SHADER_KEY_BYTES;++i) {
        if (shader[i]!=data->shader_key[i]) return 0;
        any|=shader[i];
    }
    if (!any || !cup_rt_store_ref(blur+12,shader,CUP_U_OPENING_SHADER_ASSET)) return 0;
    for (unsigned i=0;i<4;++i) {
        blur[4+i]=(unsigned char)(data->blur_size>>(8u*i));
        blur[8+i]=(unsigned char)(data->iterations>>(8u*i));
    }
    return 1;
}
