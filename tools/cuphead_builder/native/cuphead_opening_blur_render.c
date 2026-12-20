#include <float.h>
#include "cuphead_opening_blur_render.h"
#include "cuphead_start_fx_initialize.h"
#include "cuphead_boot_settings.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"

#if defined(__FAST_MATH__)
#error Original binary32 control flow requires strict floating-point arithmetic.
#endif
_Static_assert(FLT_RADIX==2 && FLT_MANT_DIG==24 && sizeof(float)==4,"binary32");
typedef union { float f; uint32_t u; } BlurFloat;

static uint32_t word(const unsigned char *p)
{
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
static float number(uint32_t u) { return ((BlurFloat){.u=u}).f; }
static uint32_t bits(float f) { return ((BlurFloat){.f=f}).u; }
static float mul(float a,float b) { volatile float c=a*b; return c; }
static float sub(float a,float b) { volatile float c=a-b; return c; }
static float divide(float a,float b) { volatile float c=a/b; return c; }
static int dim(uint32_t n) { return n && n<=0x7fffffffu; }
static unsigned char *material(unsigned char *p)
{
    return (unsigned char *)(uintptr_t)word(p+16u);
}

static int original(CupOpeningBlurRender *s,uint32_t frame,uint32_t epoch,
    unsigned char *effect,unsigned char *src,unsigned char *dst,
    CupOpeningBlurSubmit *submit,CupOpeningBlurDrawSubmit draw)
{
    if (!s || s->busy || !s->current || !s->resources || !src || src==dst || (draw && (!submit || submit->busy || submit->managed_parameter))) return 0;
    s->busy=1u;
    const uint32_t g=cup_rt_generation();
    const CupOpeningBlurRenderBinding *b=&cup_original_opening_blur_render_binding;
    uint32_t ready=2u,w=0,h=0,fmt=0,filter=0,lease=0,brightness=0;
    uint32_t vector[4]={0};
    int pinned_vector=0;
    unsigned char *data=0,*temp=0,*mat=0,*vector_owner=0;
    void *state=s->state_context?s->state_context:s->context;
    void *targets=s->target_context?s->target_context:s->context;
    int ok=0;
#define CURRENT() (g==cup_rt_generation() && s->current(s->context,frame)==1 && g==cup_rt_generation())
#define CALL(f,...) (s->f(s->context,__VA_ARGS__)==1 && CURRENT())
#define STATE(f,...) (s->f(state,__VA_ARGS__)==1 && CURRENT())
#define SETTINGS() (STATE(settings,&data) && cup_rt_matches_payload(data,CUP_BOOT_SETTINGS_TYPE,56u))
    if (!CURRENT() || !cup_rt_matches_payload(effect,CUP_OPENING_BLUR_GAMMA,20u) ||
        !STATE(resources,effect,&ready) || ready>1u) goto done;
    if (!ready) {
        ok=s->plain && CALL(plain,src,dst);
        goto done;
    }
    if (!s->width || !s->height || !s->format || !s->set_filter || !s->settings ||
        !s->filter || !s->brightness || !s->pow || !s->vector || !s->acquire || (!draw && !s->blit) ||
        !s->drop || !b->property || !b->length || b->overscan_offset>52u) goto done;
    if (!STATE(width,src,&w) || !STATE(height,src,&h) || !dim(w) || !dim(h) || !SETTINGS()) goto done;
    const float ratio=number(0x3fe38e39u);
    const float aspect=divide((float)w,(float)h);
    const float zoom=aspect<ratio?divide(aspect,ratio):1.0f;
    const float scaled_zoom=mul(zoom,sub(1.0f,mul(number(0x3dcccccdu),number(word(data+b->overscan_offset)))));
    if (!STATE(height,src,&h) || !dim(h) || !SETTINGS() || !STATE(filter,data,&filter)) goto done;
    float scale=mul(divide((float)h,1080.0f),scaled_zoom);
    if (filter==2u) scale=mul(scale,number(0x3faccccdu));
    if (!cup_rt_matches_payload(effect,CUP_OPENING_BLUR_GAMMA,20u)) goto done;
    mat=material(effect);
    const unsigned char *key=cup_rt_intern_string(b->property,b->length);
    if (!mat || !key) goto done;
    const uint32_t size=word(effect+4u);
    vector_owner=mat;
    vector[0]=bits(mul(number(size),scale));
    vector[1]=bits(mul(number(size^0x80000000u),scale));
    if (!SETTINGS() || !STATE(brightness,data,&brightness) ||
        !STATE(pow,0x3fb33333u,brightness^0x80000000u,&vector[2]) ||
        !STATE(vector,mat,key,vector) || !STATE(set_filter,src,1u) ||
        !STATE(width,src,&w) || !STATE(height,src,&h) || !dim(w) || !dim(h) || !STATE(format,src,&fmt) ||
        !(s->acquire(targets,w,h,0u,fmt,&temp,&lease)==1 && CURRENT()) || !lease || !temp || temp==src || temp==dst) goto done;
    if (!cup_rt_matches_payload(effect,CUP_OPENING_BLUR_GAMMA,20u) || !(mat=material(effect))) goto done;
    if (draw && mat!=vector_owner) goto done;
    if (draw) {
        submit->managed_parameter=vector;
        pinned_vector=1;
    }
    CupOpeningBlurTicket ticket={g,epoch,frame,0,lease,src,temp,dst,mat};
    if (!(draw ? (draw(submit,&ticket)==1 && CURRENT()) : CALL(blit,src,temp,mat,0u)) ||
        !SETTINGS() || !STATE(filter,data,&filter) ||
        !cup_rt_matches_payload(effect,CUP_OPENING_BLUR_GAMMA,20u) || !(mat=material(effect))) goto done;
    ticket.pass=filter==1u?2u:filter==2u?3u:1u;
    if (draw && mat!=vector_owner) goto done;
    ticket.material=mat; /* original re-reads the material after GetData */
    ok=draw ? (draw(submit,&ticket)==1 && CURRENT()) : CALL(blit,temp,dst,mat,ticket.pass);
done:
    if (pinned_vector) submit->managed_parameter=0;
    if (lease) {
        const int dropped=s->drop(targets,lease,ok);
        ok=ok && dropped==1 && CURRENT();
    }
    s->busy=0u;
    return ok;
#undef SETTINGS
#undef CALL
#undef STATE
#undef CURRENT
}

int cup_opening_blur_render_original(CupOpeningBlurRender *s,uint32_t frame,
                                    unsigned char *effect,unsigned char *src,unsigned char *dst)
{
    return original(s,frame,0,effect,src,dst,0,0);
}

int cup_opening_blur_render_submit_bound(CupOpeningBlurRender *s,uint32_t frame,uint32_t epoch,
    unsigned char *effect,unsigned char *src,unsigned char *dst,
    CupOpeningBlurSubmit *submit,CupOpeningBlurDrawSubmit draw)
{
    return epoch && frame && submit && draw && dst &&
        original(s,frame,epoch,effect,src,dst,submit,draw);
}
