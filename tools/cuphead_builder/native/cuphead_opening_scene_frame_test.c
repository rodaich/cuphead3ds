#include "cuphead_opening_scene_frame.h"
#include <assert.h>
#include "cuphead_boot_settings.h"

static CupOpeningSceneFrame owner;
static CupBootStartFlow flow;
static CupOpeningSubmitCpu cpu;
static unsigned char effect,object,source,dest,material,services_cookie,settings_data,settings_cookie;
static unsigned mode,composed,finals,commits,submitted,plain_calls,settings_calls;
static unsigned chains;
static uint32_t generation=7, epoch=11, revision=1;
static int filter(void *ctx,const unsigned char *data,uint32_t *out)
{ (void)ctx;(void)data;(void)out;return 0; }
static const CupStartFxRender unity={.context=&services_cookie,.settings_filter=filter};
int cup_rt_matches_payload(const unsigned char *p,uint32_t tag,uint32_t bytes)
{ return p==&settings_data && tag==CUP_BOOT_SETTINGS_TYPE && bytes==56u; }
static int boot_settings(void *ctx,unsigned char **out)
{
    assert(ctx==&settings_cookie && owner.busy);
    ++settings_calls;
    *out=mode==9?&object:&settings_data;
    if (mode==8) ++epoch;
    return 1;
}

uint32_t cup_rt_generation(void) { return generation; }
uint32_t cup_u_scene_membership_world_epoch(uint32_t g) { return g==generation?epoch:0; }
uint32_t cup_u_scene_membership_world_revision(uint32_t g) { return g==generation?revision:0; }
uint32_t cup_rt_typeof(const unsigned char *p) { return p==&effect ? CUP_START_FX_COMPONENT : 0; }
int cup_u_read_component_gameobject(const unsigned char *p,unsigned char **go) {
    if (p!=&effect) return 0;
    *go=&object;
    return 1;
}

static int compose(void *ctx,uint32_t g,uint32_t e,uint32_t frame,unsigned char *fx,CupOpeningSceneTargets *t) {
    assert(ctx==&owner && fx==&effect);
    assert(!cup_opening_scene_frame_draw(ctx,g,e,frame,0));
    ++composed;
    *t=(CupOpeningSceneTargets){g,e,frame,fx,&source,&dest};
    if (mode==1) t->destination=&source;
    if (mode==2) ++epoch;
    if (mode==10) ++revision;
    return 1;
}
static int active(void *ctx,const CupOpeningSceneTargets *t) {
    if (mode==11) ++revision;
    return ctx==&owner && t->frame==flow.frame && t->source==&source && t->destination==&dest;
}
static int finish(void *ctx,const CupOpeningSceneTargets *t,int commit) {
    assert(ctx==&owner && t->frame==flow.frame && owner.busy);
    ++finals;
    commits+=commit!=0;
    return 1;
}
static int cpu_active(void *ctx,const CupOpeningCpuTicket *t) { (void)ctx;(void)t;return 1; }
static int cpu_capture(void *ctx,const CupOpeningCpuTicket *t,const CupOpeningMaterial *m,
                       CupOpeningCpuDraw *d) { (void)ctx;(void)t;(void)m;(void)d;return 1; }
static int cpu_publish(void *ctx,const CupOpeningCpuTicket *t,const CupOpeningRasterSurface *d) {
    (void)ctx;(void)t;(void)d;return 1;
}

int cup_opening_render_draw_with_scene_services(CupOpeningRenderDraw *draw,const CupStartFxRender *backend,
    void *ctx,CupOpeningRenderActive bound,CupOpeningRenderBlit submit,CupOpeningRenderPlain plain,CupOpeningRenderExtent extent,CupOpeningRenderSettings settings,uint32_t e,
    unsigned char *fx,unsigned char *src,unsigned char *dst) {
    assert(draw==&owner.draw && ctx==&owner && backend==&unity && backend->context==&services_cookie &&
           fx==&effect && src==&source && dst==&dest && bound(ctx,generation,e)==1);
    uint32_t w=0,h=0;
    assert(extent && !extent(ctx,generation,e,dst,&w,&h) && !w && !h);
    if (!extent(ctx,generation,e,src,&w,&h)) {
        assert(mode==7 && !w && !h);
        return 0;
    }
    assert(w==400 && h==240);
    unsigned char *data=0;
    if (!settings(ctx,generation,e,&data)) {
        assert((mode==8 || mode==9) && !data);
        return 0;
    }
    assert(data==&settings_data);
    if (mode>=4 && mode!=13) return plain(ctx,generation,e,src,dst);
    return submit(ctx,generation,e,src,dst,&material,1,0);
}
int cup_opening_submit_cpu(void *ctx,uint32_t g,uint32_t e,unsigned char *src,unsigned char *dst,
    unsigned char *mat,uint32_t pass,const CupOpeningMaterial *numeric) {
    assert(ctx==&cpu && cpu.frame==flow.frame && src==&source && dst==&dest &&
           mat==&material && g==generation && e==epoch && pass==1 && !numeric);
    ++submitted;
    if (mode==3) ++generation;
    if (mode==13) ++revision;
    return 1;
}

static int stage_plain(void *ctx,const CupOpeningSceneTargets *t) {
    assert(ctx==&owner && t==&owner.targets && owner.busy);
    ++plain_calls;
    if (mode==6) ++epoch;
    if (mode==12) ++revision;
    return mode!=5;
}

static int source_extent(void *ctx,const CupOpeningSceneTargets *t,uint32_t *w,uint32_t *h)
{
    assert(ctx==&owner && t==&owner.targets && owner.busy);
    *w=400;*h=240;
    if (mode==7) ++epoch;
    return 1;
}

static int camera_effect(void *ctx,unsigned char **out)
{
    assert(ctx==&chains);
    *out=&effect;
    return 1;
}

static int effect_chain(void *ctx,const CupOpeningSceneTargets *t)
{
    assert(ctx==&chains && t==&owner.targets && owner.busy && cpu.frame==t->frame);
    ++chains;
    return mode==14;
}

static void reset(void) {
    owner=(CupOpeningSceneFrame){0};
    flow=(CupBootStartFlow){.owner=&flow,.generation=generation,.frame=3,.parent_frame=3,
        .grain={.owner=&flow.grain,.receiver=&effect,.generation=generation}};
    flow.services.settings=(CupStartTitleSource){&settings_cookie,boot_settings};
    cpu=(CupOpeningSubmitCpu){.active=cpu_active,.capture=cpu_capture,.publish=cpu_publish};
    static CupOpeningSceneFrameServices services;
    services=(CupOpeningSceneFrameServices){&owner,compose,active,finish,&unity,&cpu,stage_plain,source_extent,1,{0},0,0,0};
    if (mode>=14) {
        services.effects=effect_chain;services.effects_context=&chains;services.camera_effect=camera_effect;
        flow.grain.receiver=0; /* BlurGamma may be live before Grain animation. */
    }
    flow.services.settings.settings=0;
    assert(!cup_opening_scene_frame_bind(&owner,&flow,&services));
    flow.services.settings.settings=boot_settings;
    assert(cup_opening_scene_frame_bind(&owner,&flow,&services));
}

int main(void) {
    reset();
    assert(!cup_opening_scene_frame_draw(&owner,7,11,3,1));
    assert(!cup_opening_scene_frame_draw(&owner,7,11,4,0));
    assert(!composed);
    assert(cup_opening_scene_frame_draw(&owner,7,11,3,0));
    assert(!cup_opening_scene_frame_draw(&owner,7,11,3,0));
    assert(composed==1 && finals==1 && submitted==1 && commits==1);
    for (mode=1;mode<=3;++mode) {
        reset();
        assert(!cup_opening_scene_frame_draw(&owner,generation,epoch,3,0));
        assert(owner.failed && !owner.busy);
    }
    assert(composed==4 && finals==4 && submitted==2 && commits==1);
    for (mode=4;mode<=9;++mode) {
        reset();
        assert(cup_opening_scene_frame_draw(&owner,generation,epoch,3,0)==(mode==4));
    }
    assert(plain_calls==3 && commits==2 && finals==10 && submitted==2 && settings_calls==7);
    const uint32_t previous_epoch=epoch;
    for (mode=10;mode<=13;++mode) {
        reset();
        const uint32_t previous_revision=revision;
        assert(!cup_opening_scene_frame_draw(&owner,generation,epoch,3,0));
        assert(owner.failed && !owner.busy && !owner.frame_revision &&
               revision==previous_revision+1 && epoch==previous_epoch);
    }
    assert(plain_calls==4 && commits==2 && finals==14 && submitted==3);
    reset();
    revision=0;
    assert(!cup_opening_scene_frame_draw(&owner,generation,epoch,3,0) && !owner.last_frame);
    ++revision;
    for (mode=14;mode<=15;++mode) {
        reset();
        assert(cup_opening_scene_frame_draw(&owner,generation,epoch,3,0)==(mode==14));
    }
    assert(chains==2 && commits==3 && finals==16 && submitted==3 && plain_calls==4);
    return 0;
}
