#include <assert.h>
#include "cuphead_opening_pipeline_3ds.h"

static CupOpeningPipeline3ds pipe;
static CupOriginalDeviceBoot boot;
static CupOriginalDeviceBootServices svc;
static CupOpeningDraw3ds draw;
static CupOpeningSurfaces3ds surf;
static CupOpeningCameraLifecycle life;
static CupOpeningCameraInstance instance;
static CupBootRendererAwakeState awake;
static CupBootRendererSetupLayout layout;
static unsigned scope_ok,grain_starts,blur_starts,scheduled;
static unsigned char bytes[3],wrappers[3];
static unsigned opened,retired,stages,fail_texture,fail_effect,hold,fail_retire,live_renderer;
static int describe(void *c,const CupOpeningCpuTicket *t,const CupOpeningSampleRoute *r,
    const unsigned char *tex,CupOpeningCameraSourceBinding *o)
{ (void)c;(void)t;(void)r;(void)tex;(void)o; assert(0); return 0; }
static int attest(void *c,const CupOpeningSceneTargets *t,uint32_t *o)
{ (void)c;(void)t;(void)o; assert(0); return 0; }

int cup_original_device_boot_opening_start_scope(const CupOriginalDeviceBoot *b,
    uint32_t g,uint32_t e,uint32_t f)
{ return scope_ok && b==&boot && g==7 && e==3 && f>=18 && f<=20; }

int cup_opening_camera_lifecycle_start(CupOpeningCameraLifecycle *l,const CupBootRendererAwakeState *a,
    const CupBootRendererSetupLayout *s,uint32_t g,uint32_t e,uint32_t f,unsigned char *r)
{
    assert(l==&life && a==&awake && s==&layout && g==7 && e==3 && f==19 && r==wrappers);
    assert(!cup_opening_pipeline_3ds_start(&pipe,l,g,e,f,CUP_OPENING_START_GRAIN));
    assert(blur_starts==1);
    return ++grain_starts==1;
}
int cup_opening_camera_lifecycle_blur_start(CupOpeningCameraLifecycle *l,const CupBootRendererAwakeState *a,
    const CupBootRendererSetupLayout *s,uint32_t g,uint32_t e,uint32_t f,unsigned char *r)
{
    assert(l==&life && a==&awake && s==&layout && g==7 && e==3 && f==19 && r==wrappers+1);
    assert(!grain_starts);
    return ++blur_starts==1;
}

static int start_order(void *c,const CupOpeningCameraLifecycle *l,uint32_t g,uint32_t e,
    uint32_t f,CupOpeningStartBatch3ds *out)
{
    assert(c==&life && l==&life && g==7 && e==3 && pipe.busy);
    assert(!svc.schedule_opening(&pipe,g,e,f));
    assert(!cup_opening_pipeline_3ds_start(&pipe,&life,g,e,f,CUP_OPENING_START_GRAIN));
    ++scheduled;
    if (f==18) assert(!life.activated);
    else if (f==19) *out=(CupOpeningStartBatch3ds){2,{CUP_OPENING_START_BLUR,CUP_OPENING_START_GRAIN}};
    else *out=(CupOpeningStartBatch3ds){2,{CUP_OPENING_START_GRAIN,CUP_OPENING_START_GRAIN}};
    return 1;
}

int cup_opening_rt_camera_3ds_bind(CupOpeningRtCamera3ds *r,CupOpeningRtBank3ds *b,void *g,
    CupOpeningDescribeCameraSource d,CupOpeningAttestPlain a)
{ assert(r==&pipe.camera && b==&pipe.bank && g==&draw && d==describe && a==attest); return 1; }
int cup_opening_rt_camera_3ds_describe(void *c,const CupOpeningCpuTicket *t,
    const CupOpeningSampleRoute *r,const unsigned char *x,CupOpeningCameraSourceBinding *o)
{ return describe(c,t,r,x,o); }
int cup_opening_rt_camera_3ds_attest(void *c,const CupOpeningSceneTargets *t,uint32_t *o)
{ return attest(c,t,o); }
int cup_opening_rt_camera_3ds_resolve(void *c,const CupOpeningCameraComponents *cam,uint32_t g,uint32_t e,
    uint32_t f,unsigned char **s,unsigned char **d,const CupOpeningRasterSurface **o)
{ (void)c;(void)cam;(void)g;(void)e;(void)f;(void)s;(void)d;(void)o; assert(0);return 0; }

int cup_opening_rt_3ds_open(CupOpeningRt3ds *r,const CupOpeningRasterSurface *rows,
    uint32_t format,uint32_t proof,uint8_t filter,uint8_t u,uint8_t v)
{
    assert(opened<3 && rows->rgba==&bytes[opened] && !format && proof==7 && filter==opened%2 &&
        u==opened && v==3-opened);
    if (fail_texture==opened+1) return 0;
    r->owner=r;
    r->rows=*rows;
    r->wrapper=&wrappers[opened++];
    return 1;
}
int cup_opening_rt_3ds_close(CupOpeningRt3ds *r)
{
    assert(!pipe.mount.owner && !pipe.bank.owner && r->owner==r && retired<opened &&
        r->wrapper==&wrappers[opened-1-retired]);
    if (fail_retire) { fail_retire=0; return 0; }
    ++retired; r->owner=0; return 1;
}
static int observe(void *ctx,const CupOpeningPreEffectScope3ds *scope,
    CupOpeningObservedPreEffectClear3ds *out)
{ (void)ctx;(void)scope;(void)out;assert(0);return 0; }

static int render(void *ctx,const CupDeviceBeforeEffectCamera *camera)
{ (void)ctx;(void)camera;assert(0);return 0; }

static int settle(void *ctx,uint32_t g,uint32_t f)
{ (void)ctx;(void)g;(void)f;assert(0);return 0; }
int cup_original_opening_startup_mount_3ds(CupOpeningStartupMount3ds *m,
    CupOriginalDeviceBoot *b,CupOriginalDeviceBootServices *v,CupOpeningDraw3ds *d,
    CupOpeningSurfaces3ds *s,const CupOpeningStartupOps3ds *o)
{
    assert(m==&pipe.mount && b==&boot && v==&svc && d==&draw && s==&surf &&
        o->context==&pipe.camera && o->describe==cup_opening_rt_camera_3ds_describe &&
        o->attest_plain==cup_opening_rt_camera_3ds_attest && o->resolve==cup_opening_rt_camera_3ds_resolve &&
        o->observe_before_effect==(live_renderer?NULL:observe) &&
        o->render_before_effect==(live_renderer?render:NULL) &&
        o->settle_before_effect==(live_renderer?settle:NULL) &&
        o->observation_context==(live_renderer?(void *)&life:(void *)&boot) &&
        opened==3 && stages==0);
    m->owner=m; m->draw=d; m->pass.offscreen=&s->offscreen; ++stages; return 1;
}
int cup_original_opening_startup_unmount_3ds(CupOpeningStartupMount3ds *m)
{ assert(m==&pipe.mount); if (hold) return 0; m->owner=0; return 1; }
int cup_opening_rt_bank_3ds_bind_mounted(CupOpeningRtBank3ds *b,CupOpeningTargets3ds *r,
    CupOpeningRt3ds *s,CupOpeningRt3ds *i,CupOpeningRt3ds *t)
{
    assert(b==&pipe.bank && r==&pipe.mount.registry && s==&pipe.source && i==&pipe.intermediate &&
        t==&pipe.terminal && stages==1);
    b->owner=b; ++stages; return 1;
}
int cup_opening_rt_bank_3ds_unbind(CupOpeningRtBank3ds *b)
{ assert(b->owner==b && !pipe.mount.owner && !retired); b->owner=0; return 1; }
int cup_opening_rt_camera_3ds_effect_renderer(const CupOpeningRtCamera3ds *r,CupOpeningEffectRenderer3ds *e)
{ assert(r==&pipe.camera && e->context==&life && stages++==2); e->target_context=&pipe.bank; return 1; }
int cup_opening_effect_targets_3ds_bind_live(CupOpeningEffectTargets3ds *t,CupOpeningCameraPass3ds *p,
    CupOpeningTargets3ds *r,unsigned char *i,const CupOpeningRasterSurface *s,
    const CupOpeningEffectRenderer3ds *e,CupOpeningChainOps *o)
{
    assert(t==&pipe.targets && p==&pipe.mount.pass && r==&pipe.mount.registry && i==&wrappers[1] &&
        s==&pipe.intermediate.rows && e->context==&life && e->target_context==&pipe.bank && stages++==3);
    o->context=t; return 1;
}
int cup_original_opening_effects_3ds_bind(CupOpeningEffects3ds *e,CupOpeningCameraPass3ds *p,
    const CupOpeningCameraLifecycle *l,const CupOpeningChainOps *o,CupOpeningSceneFrameServices *svc_out)
{
    assert(e==&pipe.effects && p==&pipe.mount.pass && l==&life && o->context==&pipe.targets &&
        svc_out==&svc.opening && stages++==4);
    e->chain.lifecycle=l;
    return !fail_effect;
}
int main(void)
{
    surf=(CupOpeningSurfaces3ds){.owner=&surf,.rows=bytes,.rows_bytes=384000,.destination={.rgba=&bytes[2]}};
    CupOpeningPipelineOps3ds ops={.mount={.context=&draw,.describe=describe,.attest_plain=attest,
        .observe_before_effect=observe,.observation_context=&boot},
        .effects={.context=&life},.lifecycle=&life,.start_order=start_order,.start_context=&life,.intermediate={.rgba=&bytes[1]},
        .source_state={0,7,0,0,3},.intermediate_state={0,7,1,1,2},.terminal_state={0,7,0,2,1}};
    draw.owner=&draw; draw.boot=&boot; draw.offscreen=&surf.offscreen;
    surf.offscreen.owner=&surf.offscreen; surf.offscreen.camera=&instance;
    surf.offscreen.awake=&awake; surf.offscreen.layout=&layout;
    life.owner=&life; life.generation=7; life.instance=&instance; life.effect=wrappers; life.blur=wrappers+1;
    ops.mount.render_before_effect=render;
    assert(!cup_opening_pipeline_3ds_open(&pipe,&boot,&svc,&draw,&surf,&ops) && !pipe.owner && !opened);
    ops.mount.render_before_effect=NULL;
    ops.mount.observe_before_effect=NULL;
    assert(!cup_opening_pipeline_3ds_open(&pipe,&boot,&svc,&draw,&surf,&ops) && !pipe.owner && !opened);
    ops.mount.observe_before_effect=observe;
    for (unsigned mode=0;mode<4;++mode) {
        live_renderer=mode==3;
        if (live_renderer) {
            ops.mount.observe_before_effect=NULL;
            ops.mount.render_before_effect=render;
            ops.mount.settle_before_effect=settle;
            ops.mount.observation_context=&life;
        }
        const int ready=(mode==0 || live_renderer);

        pipe=(CupOpeningPipeline3ds){0}; opened=retired=stages=0;
        fail_texture=mode==2?2:0; fail_effect=mode==1;
        assert(cup_opening_pipeline_3ds_open(&pipe,&boot,&svc,&draw,&surf,&ops)==ready);
        assert(stages==(mode==2?0:5) && pipe.ready==ready);
        assert(ready==(svc.schedule_opening!=NULL));
        assert(svc.schedule_opening_context==(ready?(void *)&pipe:NULL));
        if (mode==0) {
            assert(!svc.schedule_opening(&pipe,7,3,18) && !scheduled);
            scope_ok=1;
            assert(svc.schedule_opening(&pipe,7,3,18));
            assert(scheduled==1 && !grain_starts && !blur_starts);
            life.activated=1;
            assert(svc.schedule_opening(&pipe,7,3,19));
            assert(!svc.schedule_opening(&pipe,7,3,19));
            assert(scheduled==2 && grain_starts==1 && blur_starts==1);
            assert(!svc.schedule_opening(&pipe,7,3,20));
            assert(scheduled==3 && grain_starts==1 && blur_starts==1);
            scope_ok=0;
            life.activated=0;
        }
        assert(!cup_opening_pipeline_3ds_open(&pipe,&boot,&svc,&draw,&surf,&ops));
        CupOpeningPipeline3ds copy=pipe;
        assert(!cup_opening_pipeline_3ds_close(&copy));
        pipe.targets.leased=1;
        assert(!cup_opening_pipeline_3ds_close(&pipe));
        pipe.targets.leased=0; hold=1;
        assert(!cup_opening_pipeline_3ds_close(&pipe) && !retired);
        hold=0; fail_retire=1;
        assert(!cup_opening_pipeline_3ds_close(&pipe) && !retired && !pipe.mount.owner && !pipe.bank.owner);
        assert(cup_opening_pipeline_3ds_close(&pipe) && retired==opened && !pipe.ready && pipe.closed &&
            !svc.schedule_opening && !svc.schedule_opening_context);
        assert(cup_opening_pipeline_3ds_close(&pipe));
    }
    return 0;
}
