#include <assert.h>
#include "cuphead_opening_effect_targets_3ds.h"

enum { N=CUP_OPENING_SCANOUT_RGBA_BYTES };
static unsigned char buf[8][N],src_rt,dst_rt,tmp_rt,grain,blur;
static CupOpeningSceneFrame scene;
static CupOpeningScanout3ds scanout={.owner=&scanout,.scene=&scene,.bgr=buf[5]};
static CupOpeningOffscreen3ds offscreen;
static CupOpeningTargets3ds registry={.owner=&registry,.scanout=&scanout,.offscreen=&offscreen,
    .pair={.source_view=buf[2]},.depth=buf[3],.linear=buf[4],.fx_encoded=buf[6],.fx_encoded_bytes=N,
    .fx_rgba=buf[7],.fx_rgba_bytes=N,.scene_revision=9};
static CupOpeningSubmitCpu cpu={.output_context=&registry,.admit_output=cup_opening_targets_3ds_output};
static unsigned count=2,lose_frame,mutate,grain_calls,blur_calls;
static uint32_t plain_proof=CUP_OPENING_PLAIN_PROOF;
static CupOpeningBlurRender render;
static CupOpeningBlurSubmit submit;
static unsigned char *received_from,*received_to;
static CupOpeningRasterSurface raster(unsigned char *a)
{
    return (CupOpeningRasterSurface){a,CUP_OPENING_SCANOUT_W,CUP_OPENING_SCANOUT_H,CUP_OPENING_SCANOUT_W*4,N};
}
uint32_t cup_rt_typeof(const unsigned char *o)
{
    return (o==&src_rt || o==&dst_rt || o==&tmp_rt)?CUP_OPENING_CHAIN_TEXTURE:0;
}
int cup_u_is_known_object(const unsigned char *o,uint32_t k){return k && cup_rt_typeof(o)==k;}
unsigned cup_u_equal(unsigned char *a,unsigned char *b){return a==b;}
int cup_opening_camera_pass_3ds_current(void *p,const CupOpeningSceneTargets *t)
{
    return p && t==&scene.targets && !lose_frame;
}
int cup_opening_targets_3ds_plain_destination(void *ctx,const CupOpeningSceneTargets *t,CupOpeningRasterSurface *d)
{
    if (ctx!=&registry || t!=&scene.targets || lose_frame) return 0;
    *d=raster(buf[1]);
    return 1;
}
int cup_opening_targets_3ds_output(void *ctx,const CupOpeningCpuTicket *t,const CupOpeningRasterSurface *d)
{
    return ctx && t && d;
}
int cup_opening_blur_submit(CupOpeningBlurSubmit *b,const CupOpeningBlurTicket *t){return b && t;}
int cup_opening_blur_render_submit_bound(CupOpeningBlurRender *r,uint32_t f,uint32_t e,
    unsigned char *effect,unsigned char *from,unsigned char *to,CupOpeningBlurSubmit *b,
    int (*perform)(CupOpeningBlurSubmit *,const CupOpeningBlurTicket *))
{
    assert(r==&render && b==&submit && perform==cup_opening_blur_submit);
    assert(f==scene.targets.frame && e==scene.targets.epoch && effect==&blur);
    assert(from==received_from && to==received_to);
    ++blur_calls;
    if (mutate) lose_frame=1;
    return 1;
}
static int observe(void *ctx,const CupOpeningSceneTargets *t,uint8_t *n,uint8_t order[2])
{
    assert(ctx==&count && t==&scene.targets);
    *n=count;
    if (count) order[0]=CUP_OPENING_EFFECT_GRAIN;
    if (count==2) order[1]=CUP_OPENING_EFFECT_BLUR;
    return 1;
}
static int attest(void *ctx,const CupOpeningSceneTargets *t,uint32_t *proof)
{
    (void)ctx;
    assert(t==&scene.targets);
    *proof=plain_proof;
    return 1;
}
static int draw(void *ctx,const CupOpeningChainStep *x,
    const CupOpeningRasterSurface *src,const CupOpeningRasterSurface *dst)
{
    assert(ctx==&count && x->component==&grain && x->effect==CUP_OPENING_EFFECT_GRAIN);
    assert(src->rgba==x->source.backing && dst->rgba==x->destination.backing);
    assert(!scanout.staged.frame);
    dst->rgba[0]=src->rgba[0]+1;
    ++grain_calls;
    return 1;
}
static int draw_blur(void *ctx,const CupOpeningChainStep *x,
    const CupOpeningRasterSurface *src,const CupOpeningRasterSurface *dst,
    CupOpeningBlurRender **r,CupOpeningBlurSubmit **b)
{
    assert(ctx==&count && x->component==&blur && x->effect==CUP_OPENING_EFFECT_BLUR);
    assert(src->rgba==x->source.backing && dst->rgba==x->destination.backing);
    assert(src->rgba[0]==45 && !scanout.staged.frame);
    received_from=x->source.texture;
    received_to=x->destination.texture;
    dst->rgba[0]=src->rgba[0]+1;
    *r=&render;
    *b=&submit;
    return 1;
}
int main(void)
{
    static unsigned char intermediate[N];
    CupOpeningCameraPass3ds p={.owner=&p,.cpu=&cpu,.scanout=&scanout,.offscreen=&offscreen,
        .attest_plain=attest,.source=raster(buf[0])};
    CupOpeningEffectTargets3ds s={0},alias={0};
    const CupOpeningEffectRenderer3ds renderer={&count,observe,draw,draw_blur};
    CupOpeningChainOps v={0},bad={0};
    CupOpeningRasterSurface mid=raster(intermediate),bad_mid=raster(buf[6]+16);
    assert(cup_opening_effect_targets_3ds_bind(&s,&p,&registry,&tmp_rt,&mid,&renderer,&v));
    assert(cup_opening_effect_targets_3ds_bind(&alias,&p,&registry,&tmp_rt,&bad_mid,&renderer,&bad));
    scene.targets=(CupOpeningSceneTargets){3,4,5,&grain,&src_rt,&dst_rt};
    const CupOpeningSceneTargets *t=&scene.targets;
    CupOpeningChainPlan a={0},fake;
    CupOpeningRasterSurface out={0};
    assert(!bad.plan(bad.context,t,&a) && !a.intermediate_lease);
    assert(v.plan(v.context,t,&a) && a.intermediate_lease==5 && v.active(v.context,t,&a,1));
    assert(!v.plan(v.context,t,&fake) && !v.view(v.context,t,&a.intermediate,&mid));
    fake=a; fake.revision++;
    assert(!v.active(v.context,t,&fake,1));
    CupOpeningChainStep g={t,&a,&grain,a.source,a.intermediate,CUP_OPENING_EFFECT_GRAIN,0};
    CupOpeningChainStep b={t,&a,&blur,a.intermediate,a.destination,CUP_OPENING_EFFECT_BLUR,1};
    buf[0][0]=44;
    assert(!v.step(v.context,&b,&out));
    assert(v.step(v.context,&g,&out) && v.view(v.context,t,&a.intermediate,&out) && out.rgba[0]==45);
    assert(v.step(v.context,&b,&out) && v.view(v.context,t,&a.destination,&out) && out.rgba[0]==46);
    assert(!v.retire(v.context,t,6) && v.retire(v.context,t,5) && !v.retire(v.context,t,5));
    scanout.staged=*t;
    assert(v.active(v.context,t,&a,0) && v.view(v.context,t,&a.destination,&out));
    assert(blur_calls==1 && grain_calls==1);

    scanout.staged.frame=0;
    scene.targets.frame=6;
    assert(v.plan(v.context,t,&a) && v.step(v.context,&g,&out));
    mutate=1;
    assert(!v.step(v.context,&b,&out) && !v.view(v.context,t,&a.destination,&out));
    assert(v.retire(v.context,t,6));
    mutate=lose_frame=0;
    scene.targets.frame=7;
    count=0;
    assert(v.plan(v.context,t,&a) && a.intermediate_lease==0);
    CupOpeningChainStep plain={t,&a,0,a.source,a.destination,0,0};
    assert(v.step(v.context,&plain,&out) && v.view(v.context,t,&a.destination,&out));
    assert(out.rgba[0]==44);
    scene.targets.frame=8;
    plain_proof=0;
    assert(v.plan(v.context,t,&a) && !v.step(v.context,&plain,&out));
    assert(!v.view(v.context,t,&a.destination,&out));
    return 0;
}
