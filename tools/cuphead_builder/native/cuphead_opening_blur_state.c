#include <float.h>
#include <math.h>
#include "cuphead_opening_blur_state.h"
#include "cuphead_boot_settings.h"
#include "cuphead_object_arena.h"

#if defined(__FAST_MATH__)
#error Original unordered branch and double Pow must not be rewritten.
#endif
_Static_assert(FLT_RADIX==2 && FLT_MANT_DIG==24 && DBL_MANT_DIG==53 && sizeof(float)==4,"IEEE Math.Pow boundary");
typedef union { uint32_t u; float f; } Word;
enum { PLAYER_DATA=0x0200040b, SETTINGS_BYTES=56, PLAYER_BYTES=104 };

static uint32_t word(const unsigned char *p)
{
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
static void put(unsigned char *p,uint32_t u)
{
    for (unsigned i=0;i<4;++i) p[i]=(unsigned char)(u>>(8u*i));
}
static int current(const CupOpeningBlurState *s)
{
    return s && s->generation && s->generation==cup_rt_generation() && !s->busy &&
        s->ops.current(s->ops.context)==1 && s->generation==cup_rt_generation();
}
static int settings(CupOpeningBlurState *s,unsigned char *settings)
{
    return current(s) && settings && settings==s->last_settings &&
        cup_rt_matches_payload(settings,CUP_BOOT_SETTINGS_TYPE,SETTINGS_BYTES);
}
int cup_opening_blur_state_bind(CupOpeningBlurState *s,const CupOpeningBlurStateOps *ops)
{
    const uint32_t g=cup_rt_generation();
    const CupOpeningBlurRenderBinding *b=&cup_original_opening_blur_render_binding;
    if (!g || !s || s->generation || !ops || !ops->settings || !ops->in_game || !ops->player_data ||
        !ops->current || b->brightness_offset>SETTINGS_BYTES-4u || b->brightness_offset%4u ||
        b->player_filter_offset>PLAYER_BYTES-4u || b->player_filter_offset%4u) return 0;
    *s=(CupOpeningBlurState){.generation=g,.ops=*ops};
    return 1;
}
int cup_opening_blur_state_settings(void *v,unsigned char **out)
{
    CupOpeningBlurState *s=v;
    unsigned char *data=0;
    if (!out || !current(s)) return 0;
    s->last_settings=0;
    s->busy=1;
    const int found=s->ops.settings(s->ops.context,&data);
    s->busy=0;
    if (found!=1 || !current(s) || !cup_rt_matches_payload(data,CUP_BOOT_SETTINGS_TYPE,SETTINGS_BYTES)) return 0;
    *out=s->last_settings=data;
    return 1;
}
int cup_opening_blur_state_filter(void *v,unsigned char *data,uint32_t *out)
{
    CupOpeningBlurState *s=v;
    uint32_t in_game=2;
    if (!out || !settings(s,data)) return 0;
    s->busy=1;
    const int read=s->ops.in_game(s->ops.context,&in_game);
    s->busy=0;
    if (read!=1 || in_game>1 || !settings(s,data)) return 0;
    if (!in_game) { *out=0; return 1; } /* original early return; no save touch */
    unsigned char *p=0;
    s->busy=1;
    const int found=s->ops.player_data(s->ops.context,&p);
    s->busy=0;
    if (found!=1 || !settings(s,data) || !cup_rt_matches_payload(p,PLAYER_DATA,PLAYER_BYTES)) return 0;
    *out=word(p+cup_original_opening_blur_render_binding.player_filter_offset);
    return 1;
}
int cup_opening_blur_state_brightness(void *v,unsigned char *data,uint32_t *out)
{
    CupOpeningBlurState *s=v;
    if (!out || !settings(s,data)) return 0;
    unsigned char *field=data+cup_original_opening_blur_render_binding.brightness_offset;
    const uint32_t raw=word(field),magnitude=raw&UINT32_C(0x7fffffff);
    /* Original bge.un / ble.un keep NaNs and both signed zeros unchanged.
       Compare integer encodings to preserve the original NaN payload. */
    uint32_t result=raw;
    if (magnitude>0x3f800000u && magnitude<=0x7f800000u) {
        result=(raw&0x80000000u)|0x3f800000u;
        put(field,result); /* original getter calls mutating ClampBrightness */
    }
    *out=result;
    return 1;
}
int cup_opening_blur_state_pow(void *v,uint32_t base,uint32_t exp,uint32_t *out)
{
    CupOpeningBlurState *s=v;
    const uint32_t magnitude=exp&0x7fffffffu;
    /* Bound to this original call site, not the general Mathf API. Input
       NaN is preserved by the getter; the shader's NaN output is unproved. */
    if (!out || !current(s) || base!=0x3fb33333u || magnitude>0x3f800000u) return 0;
    volatile float result=(float)pow((double)((Word){.u=base}).f,(double)((Word){.u=exp}).f);
    if (!current(s)) return 0;
    *out=((Word){.f=result}).u;
    return 1;
}
