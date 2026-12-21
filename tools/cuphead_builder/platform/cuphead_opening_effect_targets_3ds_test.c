#include <assert.h>
#include "cuphead_opening_effect_targets_3ds.h"
#include "cuphead_boot_settings.h"

enum { N=CUP_OPENING_SCANOUT_RGBA_BYTES };
static unsigned char buf[8][N],src_rt,dst_rt,tmp_rt,grain,blur;
static CupOpeningSceneFrame scene;
static CupOpeningScanout3ds scanout={.owner=&scanout,.scene=&scene,.bgr=buf[5]};
static CupOpeningOffscreen3ds offscreen;
static CupOpeningTargets3ds registry={.owner=&registry,.scanout=&scanout,.offscreen=&offscreen,
    .pair={.source_view=buf[2]},.depth=buf[3],.linear=buf[4],.fx_encoded=buf[6],.fx_encoded_bytes=N,
    .fx_rgba=buf[7],.fx_rgba_bytes=N,.scene_revision=9};
static CupOpeningSubmitCpu cpu={.output_context=&registry,.admit_output=cup_opening_targets_3ds_output};
static unsigned count=2,lose_frame,mutate,grain_calls,blur_calls,grain_has_material=1,bad_grain;
static uint32_t claimed_format,observed_revision_delta,wrong_sampling;
static CupOpeningEffectTargets3ds *grain_owner;
static unsigned char settings_data,material;
static CupStartFxRender unity;
static CupOpeningSceneFrameServices services={.unity=&unity,.cpu=&cpu,.use_boot_settings=1};
static int settings(void *ctx,unsigned char **out){(void)ctx;*out=&settings_data;return 1;}
static CupBootStartFlow flow={.owner=&flow,.generation=3,.services.settings.settings=settings};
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
static CupOpeningBlurPool pool={.owner=&pool};
static CupOpeningFxMaterialOwner blur_material;
const CupOpeningBlurRenderBinding cup_original_opening_blur_render_binding={0};
unsigned char *cup_rt_intern_string(const uint16_t *s,uint32_t n){return s && n?&material:0;}
int cup_opening_blur_material_owner_matches(const CupOpeningFxMaterialOwner *o,const unsigned char *fx,
    const unsigned char *m){return o==&blur_material && fx==&blur && m==&material;}
int cup_opening_blur_material_owner_check(void *o,unsigned char *fx,uint32_t *out)
{
    *out=1;
    return o==&blur_material && fx==&blur;
}
static int player_flag(void *v,uint32_t *out){*out=0;return v==&count;}
static int player_data(void *v,unsigned char **out){(void)v;(void)out;return 0;}
int cup_opening_blur_state_bind(CupOpeningBlurState *s,const CupOpeningBlurStateOps *ops)
{
    s->ops=*ops;
    return 1;
}
int cup_opening_blur_state_settings(void *v,unsigned char **out)
{
    const CupOpeningBlurState *s=v;
    return s->ops.settings(s->ops.context,out);
}
int cup_opening_blur_state_filter(void *v,unsigned char *d,uint32_t *out)
{
    const CupOpeningBlurState *s=v;
    assert(d==&settings_data);
    return s->ops.in_game(s->ops.context,out);
}
int cup_opening_blur_state_brightness(void *v,unsigned char *d,uint32_t *out)
{
    return cup_opening_blur_state_filter(v,d,out);
}
int cup_opening_blur_state_pow(void *v,uint32_t base,uint32_t exp,uint32_t *out)
{
    (void)v;
    *out=base+exp;
    return 1;
}
static uint32_t applied_frame;
static unsigned char *applied_wrapper;
static unsigned set_calls,ignore_filter,wrong_wrap,drift_before;
int cup_opening_blur_pool_run(CupOpeningBlurPool *p,CupOpeningBlurRender *r,CupOpeningBlurSubmit *b,
    uint32_t e,uint32_t f,unsigned char *effect,unsigned char *from,unsigned char *to,
    const CupOpeningRasterSurface *src,const CupOpeningRasterSurface *dst,
    const CupOpeningBlurProtected *ranges,size_t n,int (*current)(void *),void *ctx)
{
    assert(p==&pool && r==&render && b==&submit && src && dst && n==9 && ranges);
    assert(f==scene.targets.frame && e==scene.targets.epoch && effect==&blur);
    assert(from==received_from && to==received_to && current(ctx));
    unsigned char *data=0;
    uint32_t ready=0,w=0,h=0,filter=9,format=17;
    assert(r->state_context && r->resources(r->state_context,effect,&ready) && ready==1);
    assert(r->width(r->state_context,from,&w) && w==400);
    assert(r->height(r->state_context,from,&h) && h==240);
    assert(r->settings(r->state_context,&data) && data==&settings_data);
    assert(r->filter(r->state_context,data,&filter) && filter==0);
    assert(r->format(r->state_context,from,&format) && format==0);
    assert(!r->format(r->state_context,to,&format));
    assert(!r->set_filter(r->state_context,from,2) && !r->set_filter(r->state_context,to,1));
    assert(b->camera_filter && *b->camera_filter==0);
    const unsigned prior_set_calls=set_calls;
    const int set=r->set_filter(r->state_context,from,1);
    if (ignore_filter || wrong_wrap || drift_before) {
        assert(!set && !*b->camera_filter && set_calls==prior_set_calls+(!drift_before));
        return 0;
    }
    assert(set && *b->camera_filter==1 && applied_wrapper==from && set_calls==prior_set_calls+1);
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
static unsigned target_owner;
static int describe_target(void *ctx,const CupOpeningSceneTargets *t,const CupOpeningChainTarget *target,
    CupOpeningRtState3ds *out)
{
    assert(ctx==&target_owner && t==&scene.targets && target && target->texture && target->backing);
    *out=(CupOpeningRtState3ds){*target,t->generation,t->epoch,t->frame,
        registry.scene_revision+observed_revision_delta,400,240,claimed_format,CUP_OPENING_RT_PROOF,
        0,1,1};
    if (applied_frame==t->frame && applied_wrapper==target->texture) {
        out->filter=!ignore_filter;
        out->wrap_u=wrong_wrap?2:1;
    }
    if (drift_before && grain_owner->busy && target->texture==received_from)
        out->wrap_v=0;
    return 1;
}
static int set_target_filter(void *ctx,const CupOpeningSceneTargets *t,
    const CupOpeningRtState3ds *prior,uint32_t value)
{
    assert(ctx==&target_owner && t==&scene.targets && prior && value==1 &&
           prior->target.texture==received_from && prior->target.texture!=received_to &&
           prior->frame==t->frame && prior->epoch==t->epoch &&
           prior->generation==t->generation && prior->revision==registry.scene_revision);
    ++set_calls;
    applied_wrapper=prior->target.texture;
    applied_frame=t->frame;
    return 1;
}
static int attest(void *ctx,const CupOpeningSceneTargets *t,uint32_t *proof)
{
    (void)ctx;
    assert(t==&scene.targets);
    *proof=plain_proof;
    return 1;
}
static int grain_plain(void *ctx,const CupOpeningChainStep *x,uint32_t *proof)
{
    assert(ctx==&count && x->component==&grain && x->effect==CUP_OPENING_EFFECT_GRAIN);
    assert(!scanout.staged.frame);
    *proof=plain_proof;
    return 1;
}
int cup_rt_matches_payload(const unsigned char *o,uint32_t type,uint32_t size)
{
    return o==&settings_data && size==56 && type==CUP_BOOT_SETTINGS_TYPE;
}
int cup_opening_camera_pass_3ds_describe_rows(CupOpeningCameraPass3ds *p,const CupOpeningCpuTicket *t,
    const CupOpeningSampleRoute *route,const unsigned char *texture,const CupOpeningMip *m,CupOpeningSampler *out)
{
    assert(p && t && route && texture==t->source && m->pixels);
    *out=(CupOpeningSampler){.mips=m,.count=1,.wrap_u=CUP_OPENING_CLAMP,.wrap_v=CUP_OPENING_CLAMP,
        .min_filter=wrong_sampling?CUP_OPENING_LINEAR:CUP_OPENING_POINT,.mag_filter=CUP_OPENING_POINT};
    return 1;
}
int cup_opening_submit_cpu(void *ctx,uint32_t g,uint32_t e,unsigned char *src,unsigned char *dst,
    unsigned char *mat,uint32_t pass,const CupOpeningMaterial *numeric)
{
    assert(ctx==&cpu && mat==&material && numeric && cpu.frame==scene.targets.frame);
    CupOpeningCpuTicket t={g,e,cpu.frame,pass,src,dst,mat},forged=t;
    CupOpeningRasterSurface from={0},to={0},wrong=raster(buf[3]);
    CupOpeningSampleRoute route={0};
    CupOpeningSampler sample={0};
    cpu.busy=1;
    cpu.current=&t;
    assert(cup_opening_effect_targets_3ds_grain_views(grain_owner,&t,&from,&to));
    assert(!cup_opening_effect_targets_3ds_grain_views(grain_owner,&forged,&from,&to));
    const int sampled=cpu.source_view(cpu.source_context,&t,&route,src,&sample);
    if (wrong_sampling) {
        assert(!sampled);
        cpu.busy=0;
        cpu.current=0;
        return 0;
    }
    assert(sampled && sample.mips->pixels==from.rgba);
    assert(!cpu.admit_output(cpu.output_context,&t,&wrong));
    assert(cpu.admit_output(cpu.output_context,&t,&to));
    to.rgba[0]=from.rgba[0]+1;
    if (bad_grain) lose_frame=1;
    const int ok=cpu.publish(cpu.publish_context,&t,&to);
    assert(!cpu.publish(cpu.publish_context,&t,&to));
    cpu.busy=0;
    cpu.current=0;
    ++grain_calls;
    return ok;
}
int cup_opening_render_draw_with_scene_services(CupOpeningRenderDraw *draw,const CupStartFxRender *v,
    void *ctx,CupOpeningRenderActive active,CupOpeningRenderBlit blit,CupOpeningRenderPlain plain,
    CupOpeningRenderExtent extent,CupOpeningRenderSettings sets,uint32_t epoch,unsigned char *fx,
    unsigned char *src,unsigned char *dst)
{
    const uint32_t g=scene.targets.generation;
    uint32_t w=0,h=0;
    unsigned char *set=0;
    CupOpeningMaterial data={0};
    assert(draw && v==&unity && fx==&grain && active(ctx,g,epoch));
    assert(extent(ctx,g,epoch,src,&w,&h) && w==400 && h==240);
    assert(sets(ctx,g,epoch,&set) && set==&settings_data);
    return grain_has_material ? blit(ctx,g,epoch,src,dst,&material,0,&data) : plain(ctx,g,epoch,src,dst);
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
    const CupOpeningEffectRenderer3ds renderer={&count,observe,grain_plain,draw_blur,&pool,&blur_material,player_flag,player_data,describe_target,set_target_filter,&target_owner};
    CupOpeningChainOps v={0},bad={0};
    CupOpeningRasterSurface mid=raster(intermediate),bad_mid=raster(buf[6]+16);
    CupOpeningEffectRenderer3ds missing=renderer;
    missing.set_target_filter=NULL;
    assert(!cup_opening_effect_targets_3ds_bind_live(&s,&p,&registry,&tmp_rt,&mid,&missing,&v));
    assert(cup_opening_effect_targets_3ds_bind_live(&s,&p,&registry,&tmp_rt,&mid,&renderer,&v));
    assert(cup_opening_effect_targets_3ds_bind_live(&alias,&p,&registry,&tmp_rt,&bad_mid,&renderer,&bad));
    scene.targets=(CupOpeningSceneTargets){3,4,5,&grain,&src_rt,&dst_rt};
    grain_owner=&s;
    scene.flow=&flow;
    scene.services=&services;
    flow.parent_frame=flow.frame=cpu.frame=scene.targets.frame;
    const CupOpeningSceneTargets *t=&scene.targets;
    CupOpeningChainPlan a={0},fake;
    CupOpeningRasterSurface out={0};
    assert(!bad.plan(bad.context,t,&a) && !a.intermediate_lease);
    claimed_format=2;
    assert(!v.plan(v.context,t,&a));
    claimed_format=0;
    observed_revision_delta=1;
    assert(!v.plan(v.context,t,&a));
    observed_revision_delta=0;
    assert(v.plan(v.context,t,&a) && a.intermediate_lease==5 && v.active(v.context,t,&a,1));
    assert(!v.plan(v.context,t,&fake) && !v.view(v.context,t,&a.intermediate,&mid));
    fake=a; fake.revision++;
    assert(!v.active(v.context,t,&fake,1));
    CupOpeningChainStep g={t,&a,&grain,a.source,a.intermediate,CUP_OPENING_EFFECT_GRAIN,0};
    CupOpeningChainStep b={t,&a,&blur,a.intermediate,a.destination,CUP_OPENING_EFFECT_BLUR,1};
    buf[0][0]=44;
    assert(!v.step(v.context,&b,&out));
    assert(v.step(v.context,&g,&out) && v.view(v.context,t,&a.intermediate,&out) && out.rgba[0]==45);
    assert(v.step(v.context,&b,&out) && !submit.camera_filter && s.intermediate_state.filter==1 &&
        s.source_state.filter==0 && v.view(v.context,t,&a.destination,&out) && out.rgba[0]==46);
    assert(cpu.output_context==&registry && !cpu.publish && !cpu.source_view && !s.grain);
    assert(!v.retire(v.context,t,6) && v.retire(v.context,t,5) && !v.retire(v.context,t,5));
    scanout.staged=*t;
    assert(v.active(v.context,t,&a,0) && v.view(v.context,t,&a.destination,&out));
    assert(blur_calls==1 && grain_calls==1);

    scanout.staged.frame=0;
    flow.parent_frame=flow.frame=cpu.frame=scene.targets.frame=6;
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
    flow.parent_frame=flow.frame=cpu.frame=scene.targets.frame=9;
    count=1;
    grain_has_material=0;
    plain_proof=CUP_OPENING_PLAIN_PROOF;
    g.destination=a.destination;
    assert(v.plan(v.context,t,&a) && v.step(v.context,&g,&out) && out.rgba[0]==44);
    flow.parent_frame=flow.frame=cpu.frame=scene.targets.frame=10;
    grain_has_material=1;
    bad_grain=1;
    assert(v.plan(v.context,t,&a) && !v.step(v.context,&g,&out));
    assert(cpu.output_context==&registry && !cpu.publish && !cpu.source_view && !s.grain);
    lose_frame=bad_grain=0;
    flow.parent_frame=flow.frame=cpu.frame=scene.targets.frame=11;
    wrong_sampling=1;
    assert(v.plan(v.context,t,&a) && !v.step(v.context,&g,&out));
    wrong_sampling=0;
    count=2;
    for (unsigned mode=0;mode<3;++mode) {
        flow.parent_frame=flow.frame=cpu.frame=scene.targets.frame=12+mode;
        assert(v.plan(v.context,t,&a));
        g.destination=a.intermediate;
        assert(v.step(v.context,&g,&out));
        ignore_filter=mode==0;
        wrong_wrap=mode==1;
        drift_before=mode==2;
        assert(!v.step(v.context,&b,&out) && !v.view(v.context,t,&a.destination,&out));
        assert(v.retire(v.context,t,12+mode));
        ignore_filter=wrong_wrap=drift_before=0;
    }
    return 0;
}
