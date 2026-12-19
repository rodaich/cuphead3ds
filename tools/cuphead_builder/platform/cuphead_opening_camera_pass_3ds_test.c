#include "cuphead_opening_camera_pass_3ds.h"
#include "cuphead_opening_draw_3ds.h"
#include "cuphead_opening_targets_3ds.h"
#include <assert.h>

static _Alignas(128) unsigned char tinted[CUP_OPENING_RT_BYTES],source_pixels[CUP_OPENING_RT_BYTES],
    scanout_pixels[CUP_OPENING_SCANOUT_BYTES],dest_pixels[CUP_OPENING_RT_BYTES];
static unsigned char source,dest,fx,material;
static CupOpeningCameraPass3ds pass;
static CupOpeningSceneFrame scene;
static CupOpeningCameraInstance camera;
static CupOpeningOffscreen3ds offscreen;
static CupOpeningOffscreen3ds *private_offscreen;
static CupOpeningScanout3ds scanout;
static CupBootRendererAwakeState awake;
static CupBootRendererSetupLayout layout;
static int fixture_filter(void *c,const unsigned char *d,uint32_t *out)
{ (void)c;(void)d;(void)out;return 0; }
static CupStartFxRender unity={.settings_filter=fixture_filter};
static CupOpeningSubmitCpu cpu;
static CupOpeningSceneFrameServices services;
static uint32_t revision=1,generation=1,epoch=2,reserved,released,staged,displayed,drawn,refuse;

static unsigned view_mode,described;
static const CupOpeningSampleRoute routes[]={
    {"source",0,0,CUP_OPENING_SOURCE},{"grain",1,1,CUP_OPENING_MATERIAL}
};
const CupOpeningSampleProgram cup_original_opening_sample_programs[3]={[0]={routes,2}};
static int describe_source(void *ctx,const CupOpeningCpuTicket *t,const CupOpeningSampleRoute *r,
                           const unsigned char *image,CupOpeningCameraSourceBinding *out)
{
    assert(ctx==&pass && pass.busy && r==routes && image==&source);
    CupOpeningMip mip={0};
    assert(!cup_opening_camera_pass_3ds_source(&pass,t,image,&mip));
    ++described;
    *out=(CupOpeningCameraSourceBinding){r,image,400,240,0,1,CUP_OPENING_CAMERA_VIEW_PROOF,
        CUP_OPENING_CLAMP,CUP_OPENING_MIRROR,CUP_OPENING_POINT,CUP_OPENING_POINT,CUP_OPENING_LINEAR};
    if (view_mode==1) out->proof=0;
    if (view_mode==2) out->width=401;
    if (view_mode==3) out->mag_filter=CUP_OPENING_LINEAR;
    if (view_mode==4) out->count=2;
    if (view_mode==5) ++epoch;
    return 1;
}

uint32_t cup_u_scene_membership_world_revision(uint32_t g) { return g==generation ? revision : 0; }
uint32_t cup_rt_generation(void) { return generation; }
uint32_t cup_u_scene_membership_world_epoch(uint32_t g) { return g==generation ? epoch : 0; }
int cup_opening_camera_instance_read(const CupOpeningCameraInstance *c,const CupBootRendererAwakeState *a,
    const CupBootRendererSetupLayout *l,CupOpeningCameraComponents *out)
{
    if (c!=&camera || a!=&awake || l!=&layout) return 0;
    *out=(CupOpeningCameraComponents){.camera=&source,.renderer_camera=&dest,.effect=&fx};
    return 1;
}
int cup_opening_scanout_3ds_stage(void *v,const CupOpeningCpuTicket *ticket,const CupOpeningRasterSurface *result)
{
    assert(v==&scanout && ticket->frame==scene.last_frame && result && result->rgba && !staged);
    return ++staged==1;
}
int cup_opening_scanout_3ds_finish(void *v,const CupOpeningSceneTargets *t,int display)
{
    assert(v==&scanout && t==&scene.targets);
    if (display) { assert(staged==1); ++displayed; }
    staged=0;
    return 1;
}

static int draw(void *ctx,const CupOpeningCameraComponents *c)
{
    assert(ctx==&pass && c->effect==&fx && reserved==released+1 && pass.busy);
    assert(!services.compose(&pass,generation,epoch,scene.last_frame,&fx,&scene.targets));
    ++drawn;
    return refuse!=1;
}
int cup_opening_offscreen_3ds_render(CupOpeningOffscreen3ds *v,uint32_t g,uint32_t e,uint32_t frame,
    const unsigned char *effect,CupOpeningOffscreenDraw callback,void *ctx,const uint8_t **raw)
{
    assert(v==(callback==cup_opening_draw_3ds_render ? private_offscreen : &offscreen) && g==generation && e==epoch && effect==&fx);
    assert(callback==cup_opening_draw_3ds_render ? frame==1 : frame==scene.last_frame);
    CupOpeningCameraComponents c={0};
    c.effect=&fx;
    const int rendered=callback(ctx,&c);
    v->generation=g;v->last_frame=frame;v->completed_frame=frame;
    if (!rendered) return 0;
    size_t index=(size_t)239*4;
    tinted[index+0]=201;tinted[index+1]=33;tinted[index+2]=22;tinted[index+3]=11;
    *raw=refuse==2 ? dest_pixels : tinted;
    return 1;
}
static unsigned char lease_context;
static int reserve(void *ctx,const CupOpeningCameraComponents *c,uint32_t g,uint32_t e,uint32_t f,
    unsigned char **s,unsigned char **d)
{
    assert(ctx==&lease_context && c->effect==&fx && g==generation && e==epoch && f==scene.last_frame);
    ++reserved;
    *s=&source;*d=&dest;
    return 1;
}
static int match(void *ctx,const CupOpeningCameraComponents *c,const CupOpeningSceneTargets *t)
{ return ctx==&lease_context && c->effect==t->effect && t->source==&source && t->destination==&dest; }
static void release(void *ctx,const CupOpeningSceneTargets *t)
{
    assert(ctx==&lease_context && t->source==&source && t->destination==&dest && !staged);
    ++released;
}
static unsigned attachment_calls,material_admitted,plain_mode,plain_stages;
static _Alignas(128) uint32_t private_color[CUP_OPENING_RT_BYTES/4],private_depth[CUP_OPENING_RT_BYTES/4];
static int attest_plain(void *ctx,const CupOpeningSceneTargets *t,uint32_t *proof)
{
    assert(ctx==&pass && t->frame==1u);
    *proof=plain_mode==1 ? CUP_OPENING_PLAIN_PROOF ^ CUP_OPENING_PLAIN_REPLACE_RGBA : CUP_OPENING_PLAIN_PROOF;
    if (plain_mode==2) ++private_offscreen->last_frame;
    return 1;
}
int cup_opening_scanout_3ds_stage_plain(CupOpeningScanout3ds *v,const CupOpeningSceneTargets *t,
    const CupOpeningRasterSurface *r)
{
    assert(v!=&scanout && t==&v->scene->targets && r->rgba==dest_pixels);
    v->staged=*t;
    ++plain_stages;
    return 1;
}
static const CupOpeningFxMipRule test_rule={0};
static const CupOpeningFxMipRules test_catalog={&test_rule,1};
/* The private emitter is tested separately. Here the catalog admission
 * boundary deliberately refuses once, then suffices to exercise the wiring. */
int cup_original_opening_attach_material_mips(CupOpeningFxViews *v,CupOpeningSubmitCpu *c)
{
    assert(c->source_context && c->source_view && c->publish_context && c->publish);
    ++attachment_calls;
    if (!material_admitted) return 0;
    v->rules=&test_catalog;v->require_catalog=1;v->submit=c;c->sample_context=v;
    return 1;
}

static int fixture_active(void *ctx,const CupOpeningCpuTicket *t)
{ (void)ctx;(void)t;return 0; }
static int fixture_capture(void *ctx,const CupOpeningCpuTicket *t,const CupOpeningMaterial *m,CupOpeningCpuDraw *out)
{ (void)ctx;(void)t;(void)m;(void)out;return 0; }
static int fixture_builtin(void *ctx,const CupOpeningCpuTicket *t,unsigned stage,const char *b,const char *v,
    uint32_t offset,uint32_t *out)
{ (void)ctx;(void)t;(void)stage;(void)b;(void)v;(void)offset;(void)out;return 0; }
static int fixture_material(void *ctx,const CupOpeningCpuTicket *t,const char *name,const unsigned char **out)
{ (void)ctx;(void)t;(void)name;(void)out;return 0; }

static const CupOpeningPageCatalog fixture_source={0};
int cup_opening_draw_3ds_has_source(const CupOpeningDraw3ds *s)
{ return s->catalog==&fixture_source; }
static unsigned private_drawn;
int cup_opening_draw_3ds_render(void *ctx,const CupOpeningCameraComponents *c)
{
    CupOpeningDraw3ds *d=ctx;
    assert(d->owner==d && d->boot->opening_frame.busy && c->effect==&fx);
    ++private_drawn;
    return 1;
}
static unsigned settled,private_settled;
static int settle(void *ctx,uint32_t g,uint32_t frame)
{
    assert(ctx==&pass && pass.busy && g==generation && frame==offscreen.completed_frame);
    ++settled;
    return refuse!=3;
}
int cup_opening_draw_3ds_settle(void *ctx,uint32_t g,uint32_t frame)
{
    CupOpeningDraw3ds *d=ctx;
    assert(d->owner==d && g==generation && frame==1 && frame==d->offscreen->completed_frame);
    ++private_settled;
    return 1;
}
uint32_t cup_rt_typeof(const unsigned char *p)
{ return p==&source || p==&dest ? CUP_U_OPENING_RENDER_TEXTURE : 0; }
static int private_read(void *ctx,const CupOpeningCameraComponents *c,uint32_t g,uint32_t e,
    uint32_t frame,CupOpeningTargetPair *out)
{
    assert(ctx==&lease_context && c->effect==&fx && g==generation && e==epoch && frame==1);
    *out=(CupOpeningTargetPair){&source,&dest,source_pixels,dest_pixels,1};
    return 1;
}

static CupOpeningCameraPass3ds *private_pass;
static CupOpeningRasterSurface private_destination={dest_pixels,400,240,1600,sizeof dest_pixels};
static unsigned resolve_calls,resolve_mode;
static unsigned char fx_decoded[CUP_OPENING_RT_BYTES],fx_encoded[CUP_OPENING_RT_BYTES];
static CupOpeningRasterSurface alias_decoded={fx_decoded,400,240,1600,sizeof fx_decoded},
    alias_encoded={fx_encoded,400,240,1600,sizeof fx_encoded};
static int resolve_targets(void *ctx,const CupOpeningCameraComponents *c,uint32_t g,uint32_t e,uint32_t frame,
    unsigned char **a,unsigned char **b,const CupOpeningRasterSurface **d)
{
    assert(ctx==&pass && c->effect==&fx && g==generation && e==epoch && frame==1);
    CupOpeningTargets3ds *registry=private_pass->cpu->output_context;
    assert(registry->resolving && !registry->pair.revision);
    assert(!private_pass->ops.reserve(private_pass->ops.target_context,c,g,e,frame,a,b));
    assert(!cup_opening_targets_3ds_register(registry,e,frame,&source,&dest,&private_destination));
    ++resolve_calls;
    *a=&source;*b=resolve_mode==2 ? &source : &dest;*d=resolve_mode==4 ? &alias_decoded : resolve_mode==5 ? &alias_encoded : &private_destination;
    if (resolve_mode==1) ++revision;
    if (resolve_mode==7) *d=NULL;
    if (resolve_mode==6 || resolve_mode==7) return CUP_OPENING_TARGET_SURFACE_OWNED;
    return resolve_mode!=3 ? CUP_OPENING_TARGET_EXTERNAL : 0;
}

static void test_private_composition(void)
{
    CupOpeningCameraPass3ds p={0};
    CupOpeningSubmitCpu c={.context=&layout,.frame=17,.active=fixture_active,.capture=fixture_capture,
        .builtin=fixture_builtin,.material_texture=fixture_material};
    CupOpeningSceneFrameServices v={.context=&lease_context,.cpu=&cpu};
    static CupOriginalDeviceBoot boot;
    CupOpeningSurfaces3ds mount={.owner=&mount,.generation=generation,.offscreen=offscreen,.scanout=scanout,
        .rows=source_pixels,.scratch=source_pixels,.rows_bytes=sizeof source_pixels};
    mount.destination=private_destination;
    mount.offscreen.owner=&mount.offscreen;
    mount.scanout.owner=&mount.scanout;
    private_offscreen=&mount.offscreen;
    C3D_RenderTarget target={0};
    target.frameBuf.colorBuf=private_color;target.frameBuf.depthBuf=private_depth;
    target.frameBuf.width=CUP_OPENING_RT_WIDTH;target.frameBuf.height=CUP_OPENING_RT_HEIGHT;
    target.frameBuf.colorFmt=GPU_RB_RGBA8;target.frameBuf.depthFmt=GPU_RB_DEPTH24_STENCIL8;
    mount.offscreen.target=&target;
    CupOpeningDraw3ds drawing={.owner=&drawing,.boot=&boot,.offscreen=&mount.offscreen};
    CupOpeningTargetLease lease={0};
    assert(cup_opening_target_lease_bind(&lease,private_read,&lease_context));

    CupOpeningFxViews fx_view={.encoded=fx_encoded,.encoded_capacity=sizeof fx_encoded,
        .rgba=source_pixels,.rgba_capacity=sizeof fx_decoded};
    assert(!cup_original_opening_camera_pass_3ds_bind(&p,&mount.scanout,&drawing,&lease,describe_source,attest_plain,resolve_targets,&pass,source_pixels,
        sizeof source_pixels,&unity,&c,&fx_view,&v));
    assert(!attachment_calls && !p.owner && !c.publish && v.cpu==&cpu);
    fx_view.rgba=fx_decoded;
    assert(!cup_original_opening_camera_pass_3ds_bind(&p,&mount.scanout,&drawing,&lease,describe_source,attest_plain,resolve_targets,&pass,
        source_pixels,sizeof source_pixels,&unity,&c,&fx_view,&v));
    assert(!attachment_calls); /* scanout is from a different boot graph */
    mount.scanout.scene=&boot.opening_frame;
    assert(!cup_original_opening_camera_pass_3ds_bind(&p,&mount.scanout,&drawing,&lease,describe_source,attest_plain,resolve_targets,&pass,
        source_pixels,sizeof source_pixels,&unity,&c,&fx_view,&v));
    assert(!attachment_calls); /* caller-supplied target reader is not allowed */
    lease=(CupOpeningTargetLease){0};
    CupOpeningTargets3ds registry={0};
    assert(cup_opening_targets_3ds_bind(&registry,&boot,&mount.offscreen,&mount.scanout,&lease));
    ++lease.generation;
    assert(!cup_original_opening_camera_pass_3ds_bind(&p,&mount.scanout,&drawing,&lease,describe_source,attest_plain,resolve_targets,&pass,
        source_pixels,sizeof source_pixels,&unity,&c,&fx_view,&v));
    assert(!attachment_calls);
    --lease.generation;
    assert(!cup_original_opening_camera_pass_3ds_bind(&p,&mount.scanout,&drawing,&lease,describe_source,
        attest_plain,resolve_targets,&pass,source_pixels,sizeof source_pixels,&unity,&c,&fx_view,&v));
    assert(!attachment_calls);
    drawing.catalog=&fixture_source;
    assert(!cup_original_opening_camera_pass_3ds_bind(&p,&mount.scanout,&drawing,&lease,describe_source,
        attest_plain,resolve_targets,&pass,source_pixels,sizeof source_pixels,&unity,&c,&fx_view,&v));
    assert(!attachment_calls); /* low-level lease cannot back a private compositor */
    lease=(CupOpeningTargetLease){0};
    registry=(CupOpeningTargets3ds){0};
    assert(cup_opening_targets_3ds_mount(&registry,&boot,&mount,&lease));
    fx_view.rgba=tinted;
    assert(!cup_original_opening_camera_pass_3ds_bind(&p,&mount.scanout,&drawing,&lease,describe_source,
        attest_plain,resolve_targets,&pass,source_pixels,sizeof source_pixels,&unity,&c,&fx_view,&v));
    assert(!attachment_calls); /* effect scratch cannot alias the GX readback */
    fx_view.rgba=fx_decoded;
    assert(cup_opening_targets_3ds_unmount(&registry));
    assert(!cup_original_opening_camera_pass_3ds_mount(&p,&drawing,&mount,&registry,&lease,describe_source,
        attest_plain,resolve_targets,&pass,&unity,&c,&fx_view,&v));
    assert(!registry.owner && !lease.owner && !mount.registry);
    assert(attachment_calls==1 && !p.owner && !p.cpu && !p.scanout && !c.source_view &&
        !c.source_context && !c.publish_context && !c.publish && !c.sample_context &&
        !c.admit_output && !c.output_context &&
        !fx_view.rules && !fx_view.submit && v.context==&lease_context && v.cpu==&cpu);
    assert(c.context==&layout && c.frame==17 && c.active==fixture_active &&
        c.capture==fixture_capture && c.builtin==fixture_builtin && c.material_texture==fixture_material);
    assert(!cup_original_opening_camera_pass_3ds_bind(&p,&mount.scanout,&drawing,&lease,describe_source,attest_plain,0,
        &pass,source_pixels,sizeof source_pixels,&unity,&c,&fx_view,&v));
    assert(!registry.resolve && !registry.resolve_context && attachment_calls==1);
    material_admitted=1;
    assert(cup_original_opening_camera_pass_3ds_mount(&p,&drawing,&mount,&registry,&lease,describe_source,
        attest_plain,resolve_targets,&pass,&unity,&c,&fx_view,&v));
    assert(registry.owner==&registry && lease.owner==&lease && mount.registry==&registry);
    assert(attachment_calls==2 && p.owner==&p && p.cpu==&c && v.context==&p && v.cpu==&c &&
        c.source_context==&p && c.publish_context==&p && c.publish==cup_opening_camera_pass_3ds_publish &&
        c.sample_context==&fx_view && fx_view.rules==&test_catalog && fx_view.require_catalog);
    assert(!cup_original_opening_camera_pass_3ds_bind(&p,&mount.scanout,&drawing,&lease,describe_source,attest_plain,resolve_targets,&pass,source_pixels,
        sizeof source_pixels,&unity,&c,&fx_view,&v));
    assert(attachment_calls==2 && v.cpu==&c && !reserved && !drawn && !displayed);
    assert(p.ops.draw==cup_opening_draw_3ds_render && p.ops.context==&drawing &&
        p.ops.target_context==&lease && p.ops.source_context==&pass);
    assert(c.admit_output==cup_opening_targets_3ds_output && c.output_context==&registry &&
        v.plain && v.source_extent && v.use_boot_settings==1);
    boot.owner=&boot;boot.generation=generation;boot.session.boot_epoch=epoch;
    boot.session.phase=CUP_ORIGINAL_BOOT_OPENING;boot.session.busy=1;boot.session.frame=1;
    boot.opening_drawing=1;boot.opening_frame.owner=&boot.opening_frame;
    boot.opening_frame.busy=1;boot.opening_frame.last_frame=1;
    CupOpeningSceneTargets *active=&boot.opening_frame.targets;
    CupOpeningCameraComponents authored={.camera=&source,.renderer_camera=&dest,.effect=&fx};
    private_pass=&p;
    assert(!v.plain(v.context,active));
    assert(!cup_opening_targets_3ds_register(&registry,epoch,1,&source,&dest,&private_destination));
    unsigned char *src=0,*dst=0;
    assert(!p.ops.reserve(p.ops.target_context,&authored,generation,epoch,2,&src,&dst) && !resolve_calls);
    for (resolve_mode=1;resolve_mode<=6;++resolve_mode) {
        assert(!p.ops.reserve(p.ops.target_context,&authored,generation,epoch,1,&src,&dst));
        assert(!src && !dst && !registry.pair.revision && !registry.resolving && !lease.held.frame);
    }
    resolve_mode=7;
    boot.opening_frame.frame_revision=revision;
    assert(v.compose(v.context,generation,epoch,1,&fx,active) && resolve_calls==7 && private_drawn==1);
    assert(registry.destination==&mount.destination);
    assert(active->source==&source && active->destination==&dest && lease.held.frame==1);
    assert(!p.ops.reserve(p.ops.target_context,&authored,generation,epoch,1,&src,&dst) && resolve_calls==7);
    uint32_t width=0,height=0;
    CupOpeningSceneTargets foreign=*active;
    assert(v.source_extent && !v.source_extent(v.context,&foreign,&width,&height) && !width && !height);
    assert(v.source_extent(v.context,active,&width,&height) && width==400 && height==240);
    ++mount.offscreen.last_frame;
    assert(!v.source_extent(v.context,active,&width,&height) && width==400 && height==240);
    --mount.offscreen.last_frame;
    source_pixels[0]=74;source_pixels[3]=29;
    --fx_view.rgba_capacity;
    assert(!v.plain(v.context,active) && !dest_pixels[0] && !plain_stages);
    ++fx_view.rgba_capacity;
    plain_mode=1;
    assert(!v.plain(v.context,active) && !dest_pixels[0] && !plain_stages);
    plain_mode=2;
    assert(!v.plain(v.context,active) && !dest_pixels[0] && !plain_stages);
    --mount.offscreen.last_frame;
    plain_mode=0;
    const CupOpeningSceneTargets copied=*active;
    assert(!v.plain(v.context,&copied) && !plain_stages);
    assert(v.plain(v.context,active) && dest_pixels[0]==74 && dest_pixels[3]==29 && plain_stages==1);
    assert(!v.plain(v.context,active) && plain_stages==1);
    p.ops.release(p.ops.target_context,active);
    private_offscreen=0;
    source_pixels[0]=source_pixels[3]=dest_pixels[0]=dest_pixels[3]=0;

}

int main(void)
{
    camera.generation=generation;camera.epoch=epoch;
    offscreen.owner=&offscreen;offscreen.camera=&camera;offscreen.awake=&awake;offscreen.layout=&layout;
    offscreen.linear=(uint32_t *)(void *)tinted;
    scanout.owner=&scanout;scanout.camera=&camera;scanout.awake=&awake;scanout.layout=&layout;
    scanout.scene=&scene;scanout.bgr=scanout_pixels;
    const CupOpeningCameraPassOps ops={&pass,reserve,match,release,draw,&lease_context,describe_source,0,settle};
    test_private_composition();
    assert(!cup_opening_camera_pass_3ds_bind(&pass,&offscreen,&scanout,&ops,
        scanout_pixels,CUP_OPENING_RT_BYTES,&unity,&cpu,&services));
    assert(cup_opening_camera_pass_3ds_bind(&pass,&offscreen,&scanout,&ops,
        source_pixels,sizeof source_pixels,&unity,&cpu,&services));
    scene.owner=&scene;scene.busy=1;scene.last_frame=1;scene.frame_revision=revision;
    assert(services.compose(&pass,generation,epoch,1,&fx,&scene.targets));
    const CupOpeningCpuTicket ticket={generation,epoch,1,0,&source,&dest,&material};
    CupOpeningMip out={0};
    assert(!cup_opening_camera_pass_3ds_source(&pass,&ticket,&source,&out));
    cpu.busy=1;cpu.current=&ticket;cpu.frame=1;
    CupOpeningCpuTicket copied=ticket;
    assert(!cup_opening_camera_pass_3ds_source(&pass,&copied,&source,&out));
    assert(!cup_opening_camera_pass_3ds_source(&pass,&ticket,&dest,&out) && !out.pixels);
    assert(cup_opening_camera_pass_3ds_source(&pass,&ticket,&source,&out));
    assert(out.pixels==source_pixels && out.width==400 && out.height==240 &&
        out.pixels[0]==11 && out.pixels[1]==22 && out.pixels[2]==33 && out.pixels[3]==201);
    assert(cpu.source_context==&pass && cpu.source_view);
    const CupOpeningSampleRoute forged=routes[0];
    CupOpeningSampler view={0};
    assert(!cpu.source_view(cpu.source_context,&ticket,&forged,&source,&view));
    assert(!cpu.source_view(cpu.source_context,&ticket,routes+1,&source,&view));
    assert(!cpu.source_view(cpu.source_context,&ticket,routes,&dest,&view) && !described);
    for (view_mode=1;view_mode<=5;++view_mode) {
        assert(!cpu.source_view(cpu.source_context,&ticket,routes,&source,&view));
        assert(!view.mips);
    }
    --epoch;view_mode=0;
    assert(cpu.source_view(cpu.source_context,&ticket,routes,&source,&view) && described==6);
    assert(view.mips->pixels==out.pixels && view.mips->width==400 && view.count==1 &&
           view.wrap_v==CUP_OPENING_MIRROR && view.mip_filter==CUP_OPENING_LINEAR);
    assert(!cup_opening_camera_pass_3ds_publish(&pass,&ticket,&pass.source));
    const CupOpeningRasterSurface image={dest_pixels,400,240,1600,sizeof dest_pixels};
    assert(cpu.publish_context==&pass && cpu.publish);
    assert(!cpu.publish(cpu.publish_context,&copied,&image));
    assert(cpu.publish(cpu.publish_context,&ticket,&image));
    cpu.busy=0;cpu.current=0;
    assert(services.finish(&pass,&scene.targets,1) && released==1 && displayed==1);
    assert(!cup_opening_camera_pass_3ds_source(&pass,&ticket,&source,&out));
    assert(!cpu.source_view(cpu.source_context,&ticket,routes,&source,&view) && described==6);
    scene.last_frame=2;refuse=1;
    assert(!services.compose(&pass,generation,epoch,2,&fx,&scene.targets) && released==2 && displayed==1);
    scene.last_frame=3;refuse=0;
    assert(services.compose(&pass,generation,epoch,3,&fx,&scene.targets));
    ++offscreen.last_frame;
    assert(!services.active(&pass,&scene.targets));
    assert(!services.finish(&pass,&scene.targets,1) && released==3 && displayed==1 && drawn==3);
    scene.last_frame=5;refuse=2;
    assert(!services.compose(&pass,generation,epoch,5,&fx,&scene.targets));
    assert(reserved==4 && released==4 && displayed==1 && !pass.targets.frame && settled==4);
    scene.last_frame=6;refuse=3;
    assert(!services.compose(&pass,generation,epoch,6,&fx,&scene.targets));
    assert(reserved==5 && released==5 && displayed==1 && settled==5 && private_settled==1);
    scene.last_frame=7;refuse=0;
    assert(services.compose(&pass,generation,epoch,7,&fx,&scene.targets));
    ++revision;
    assert(!services.active(&pass,&scene.targets) &&
        !services.finish(&pass,&scene.targets,1) && reserved==6 && released==6 && displayed==1);
    return 0;
}
