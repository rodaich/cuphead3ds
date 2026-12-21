#include <assert.h>
#include "cuphead_opening_startup_mount_3ds.h"

static CupOpeningStartupMount3ds m;
static CupOriginalDeviceBoot boot;
static CupOriginalDeviceBootServices svc;
static CupOpeningDraw3ds draw;
static CupOpeningSurfaces3ds surfaces;
static CupOpeningFxViews views;
static CupOpeningSubmitCpu cpu;
static CupStartFxRender unity;
static unsigned char *wrappers[1];
static unsigned file_calls,camera_calls,closes,refuse_file,refuse_camera;
static unsigned drains,detaches,refuse_drain,refuse_detach,refuse_close,before_calls,before_allow,render_calls,render_allow,settled,settle_allow;

uint32_t cup_rt_generation(void) { return 7; }
static int describe(void *x,const CupOpeningCpuTicket *t,const CupOpeningSampleRoute *r,
                    const unsigned char *o,CupOpeningCameraSourceBinding *b)
{ (void)x;(void)t;(void)r;(void)o;(void)b;assert(0);return 0; }
static int plain(void *x,const CupOpeningSceneTargets *t,uint32_t *p)
{ (void)x;(void)t;(void)p;assert(0);return 0; }
static int resolve(void *x,const CupOpeningCameraComponents *cam,uint32_t g,uint32_t e,uint32_t f,
                   unsigned char **s,unsigned char **d,const CupOpeningRasterSurface **v)
{ (void)x;(void)cam;(void)g;(void)e;(void)f;(void)s;(void)d;(void)v;assert(0);return 0; }

static int observe_before(void *context,const CupOpeningPreEffectScope3ds *scope,
                          CupOpeningObservedPreEffectClear3ds *out)
{
    assert(context==&boot && scope->generation==7 && scope->epoch==19 && scope->frame==23 && out);
    return (int)before_allow;
}

int cup_opening_offscreen_3ds_present_observed_clear(CupOpeningOffscreen3ds *offscreen,
    const CupOriginalDeviceBoot *b,uint32_t g,uint32_t e,uint32_t f,
    CupOpeningObservePreEffectClear3ds fn,void *ctx)
{
    assert(offscreen==&surfaces.offscreen && b==&boot && fn==observe_before && ctx==&boot);
    CupOpeningPreEffectScope3ds scope={.generation=g,.epoch=e,.frame=f};
    CupOpeningObservedPreEffectClear3ds pass={0};
    ++before_calls;
    return fn(ctx,&scope,&pass);
}

static int render_before(void *ctx,const CupDeviceBeforeEffectCamera *camera)
{
    assert(ctx==&cpu && camera);
    return (int)render_allow;
}

static int render_settle(void *ctx,uint32_t g,uint32_t f)
{
    assert(ctx==&cpu && g==7 && f==23 && m.direct_pending==f);
    ++settled;
    return (int)settle_allow;
}
bool cup_opening_offscreen_3ds_device_done(void *opaque,uint32_t g,uint64_t f)
{
    CupOpeningOffscreen3ds *s=opaque;
    return s==&surfaces.offscreen && s->generation==g && s->completed_frame==f && !s->pending_frame;
}
int cup_opening_offscreen_3ds_present_before_effect_fenced(CupOpeningOffscreen3ds *s,
    const CupOriginalDeviceBoot *b,uint32_t g,uint32_t e,uint32_t f,
    CupOpeningBeforeEffectDraw fn,CupOpeningBeforeEffectSettle retire,void *ctx)
{
    assert(s==&surfaces.offscreen && b==&boot && g==7 && e==19 && f==23 && fn && retire && ctx==&m);
    const CupDeviceBeforeEffectCamera camera={0};
    s->generation=g;
    s->pending_frame=f;
    ++render_calls;
    const int drawn=fn(ctx,&camera);
    s->pending_frame=0;
    s->completed_frame=f;
    return drawn && retire(ctx,g,f);
}

int cup_original_screen_fx_sd_mount(CupStartFxFile3ds *f,uint32_t g,unsigned char **w,uint32_t n,
    CupStartFxTextureCache *cache,CupOpeningFxViews *view,CupBootStartServices *s)
{
    assert(f==&m.file && !f->owner && g==7 && w==wrappers && n==1 && cache==&m.cache &&
           view==&views && s==&svc.pipeline.boot && !s->textures);
    ++file_calls;
    if (refuse_file) return 0;
    f->owner=f;
    f->used=1;
    f->generation=g;
    s->textures=cache;
    view->payload_context=f;
    return 1;
}

int cup_original_opening_camera_pass_3ds_mount(CupOpeningCameraPass3ds *a,CupOpeningDraw3ds *d,
    CupOpeningSurfaces3ds *s,CupOpeningTargets3ds *r,CupOpeningTargetLease *l,
    CupOpeningDescribeCameraSource desc,CupOpeningAttestPlain att,CupOpeningResolveTargets res,
    void *ctx,const CupStartFxRender *u,CupOpeningSubmitCpu *c,CupOpeningFxViews *v,
    CupOpeningSceneFrameServices *out)
{
    assert(a==&m.pass && d==&draw && s==&surfaces && r==&m.registry && l==&m.lease &&
        desc==describe && att==plain && res==resolve && ctx==&views && u==&unity && c==&cpu &&
        v==&views && out==&svc.opening);
    assert(svc.pipeline.boot.textures==&m.cache && views.payload_context==&m.file && !out->context);
    ++camera_calls;
    if (refuse_camera) return 0;
    out->context=a;
    a->owner=a;
    r->owner=r;
    l->owner=l;
    s->registry=r;
    return 1;
}

int cup_start_fx_file_3ds_close(CupStartFxFile3ds *f)
{
    assert(f==&m.file && f->owner==f && svc.pipeline.boot.textures==&m.cache && views.payload_context==f);
    ++closes;
    if (refuse_close) return 0;
    f->owner=NULL;
    svc.pipeline.boot.textures=NULL;
    views.payload_context=NULL;
    return 1;
}

int cup_opening_draw_3ds_drain(CupOpeningDraw3ds *d)
{
    assert(d==&draw && m.unmounting && !cup_original_opening_startup_unmount_3ds(&m));
    ++drains;
    return !refuse_drain;
}

int cup_opening_targets_3ds_unmount(CupOpeningTargets3ds *r)
{
    assert(r==&m.registry && surfaces.registry==r && r->owner==r && m.unmounting);
    ++detaches;
    if (refuse_detach) return 0;
    surfaces.registry=NULL;
    r->owner=NULL;
    m.lease.owner=NULL;
    return 1;
}

int main(void)
{
    CupOpeningStartupOps3ds ops={.context=&views,.describe=describe,.attest_plain=plain,.resolve=resolve,
        .unity=&unity,.cpu=&cpu,.views=&views,.wrappers=wrappers,.capacity=1,
        .observe_before_effect=observe_before,.observation_context=&boot};
    draw.owner=&draw;
    draw.boot=&boot;
    draw.offscreen=&surfaces.offscreen;
    surfaces.owner=&surfaces;
    surfaces.generation=7;
    boot.attempted=1;
    assert(!cup_original_opening_startup_mount_3ds(&m,&boot,&svc,&draw,&surfaces,&ops));
    boot.attempted=0;
    svc.opening.effects_context=&boot;
    assert(!cup_original_opening_startup_mount_3ds(&m,&boot,&svc,&draw,&surfaces,&ops) && !file_calls);
    svc.opening.effects_context=NULL;
    assert(cup_original_opening_startup_unmount_3ds(&m) && !drains);
    refuse_file=1;
    assert(!cup_original_opening_startup_mount_3ds(&m,&boot,&svc,&draw,&surfaces,&ops) &&
           file_calls==1 && !camera_calls && !closes);
    assert(cup_original_opening_startup_unmount_3ds(&m) && drains==1 && !detaches && !closes);
    m=(CupOpeningStartupMount3ds){0}; /* fresh test session */
    refuse_file=0;
    refuse_camera=1;
    assert(!cup_original_opening_startup_mount_3ds(&m,&boot,&svc,&draw,&surfaces,&ops) &&
           file_calls==2 && camera_calls==1 && closes==1 && !svc.opening.context &&
           !svc.pipeline.boot.textures && !views.payload_context && !m.file.owner && !svc.draw_before_effect);
    refuse_camera=0;
    assert(!cup_original_opening_startup_mount_3ds(&m,&boot,&svc,&draw,&surfaces,&ops) && file_calls==2);
    assert(cup_original_opening_startup_unmount_3ds(&m) && drains==2 && !detaches && closes==1);
    m=(CupOpeningStartupMount3ds){0}; /* separate startup, not a retry in production */
    assert(cup_original_opening_startup_mount_3ds(&m,&boot,&svc,&draw,&surfaces,&ops) &&
           file_calls==3 && camera_calls==2 && closes==1 && svc.opening.context==&m.pass &&
           svc.pipeline.boot.textures==&m.cache && views.payload_context==&m.file);
    assert(!cup_original_opening_startup_mount_3ds(&m,&boot,&svc,&draw,&surfaces,&ops) && file_calls==3);
    assert(svc.draw_before_effect && svc.draw_before_effect_context==&m);
    assert(!svc.draw_before_effect(&m,8,19,23) && before_calls==0);
    assert(!svc.draw_before_effect(&m,7,19,23) && before_calls==1);
    before_allow=1;
    assert(svc.draw_before_effect(&m,7,19,23) && before_calls==2);
    surfaces.scanout.staged.frame=23;
    assert(!svc.draw_before_effect(&m,7,19,23) && before_calls==2);
    surfaces.scanout.staged.frame=0;
    int (*saved)(void *,uint32_t,uint32_t,uint32_t)=svc.draw_before_effect;
    CupOpeningStartupMount3ds copy=m;
    assert(!cup_original_opening_startup_unmount_3ds(&copy) && drains==2);
    boot.session.busy=1;
    assert(!cup_original_opening_startup_unmount_3ds(&m) && drains==2);
    boot.session.busy=0;
    refuse_drain=1;
    assert(!cup_original_opening_startup_unmount_3ds(&m) && drains==3 && !detaches && closes==1);
    refuse_drain=0;
    refuse_detach=1;
    assert(!cup_original_opening_startup_unmount_3ds(&m) && drains==4 && detaches==1 && closes==1);
    refuse_detach=0;
    refuse_close=1;
    assert(!cup_original_opening_startup_unmount_3ds(&m) && drains==5 && detaches==2 && closes==2 &&
           !surfaces.registry && m.file.owner && svc.opening.context==&m.pass);
    refuse_close=0;
    assert(cup_original_opening_startup_unmount_3ds(&m) && drains==6 && detaches==2 && closes==3 &&
           m.closed && !m.pass.owner && !svc.opening.context && !svc.pipeline.boot.textures &&
           !svc.draw_before_effect && !svc.draw_before_effect_context);
    assert(!saved(&m,7,19,23) && before_calls==2);
    assert(cup_original_opening_startup_unmount_3ds(&m) && drains==6 && detaches==2 && closes==3);
    m=(CupOpeningStartupMount3ds){0};
    ops.render_before_effect=render_before;
    assert(!cup_original_opening_startup_mount_3ds(&m,&boot,&svc,&draw,&surfaces,&ops) && file_calls==3);
    ops.observe_before_effect=NULL;
    ops.observation_context=&cpu;
    assert(!cup_original_opening_startup_mount_3ds(&m,&boot,&svc,&draw,&surfaces,&ops) && file_calls==3);
    ops.settle_before_effect=render_settle;
    assert(cup_original_opening_startup_mount_3ds(&m,&boot,&svc,&draw,&surfaces,&ops));
    render_allow=1;
    assert(!svc.draw_before_effect(&m,7,19,23) && render_calls==1 && before_calls==2 &&
           settled==1 && m.direct_pending==23);
    assert(!svc.draw_before_effect(&m,7,19,23) && render_calls==1 && settled==1);
    assert(!cup_original_opening_startup_unmount_3ds(&m) && settled==2 && surfaces.registry && m.file.owner);
    settle_allow=1;
    assert(cup_original_opening_startup_unmount_3ds(&m) && !m.render_before_effect &&
           settled==3 && !m.direct_pending);
    assert(!saved(&m,7,19,23) && render_calls==1);
    return 0;
}
