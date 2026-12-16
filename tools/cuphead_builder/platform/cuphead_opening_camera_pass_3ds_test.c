#include "cuphead_opening_camera_pass_3ds.h"
#include <assert.h>

static unsigned char tinted[CUP_OPENING_RT_BYTES],source_pixels[CUP_OPENING_RT_BYTES],
    scanout_pixels[CUP_OPENING_SCANOUT_BYTES],dest_pixels[CUP_OPENING_RT_BYTES];
static unsigned char source,dest,fx,material;
static CupOpeningCameraPass3ds pass;
static CupOpeningSceneFrame scene;
static CupOpeningCameraInstance camera;
static CupOpeningOffscreen3ds offscreen;
static CupOpeningScanout3ds scanout;
static CupBootRendererAwakeState awake;
static CupBootRendererSetupLayout layout;
static CupStartFxRender unity;
static CupOpeningSubmitCpu cpu;
static CupOpeningSceneFrameServices services;
static uint32_t generation=1,epoch=2,reserved,released,staged,displayed,drawn,refuse;

uint32_t cup_rt_generation(void) { return generation; }
uint32_t cup_u_scene_membership_world_epoch(uint32_t g) { return g==generation ? epoch : 0; }
int cup_opening_camera_instance_read(const CupOpeningCameraInstance *c,const CupBootRendererAwakeState *a,
    const CupBootRendererSetupLayout *l,CupOpeningCameraComponents *out)
{
    if (c!=&camera || a!=&awake || l!=&layout) return 0;
    out->effect=&fx;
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
    return !refuse;
}
int cup_opening_offscreen_3ds_render(CupOpeningOffscreen3ds *v,uint32_t g,uint32_t e,uint32_t frame,
    const unsigned char *effect,CupOpeningOffscreenDraw callback,void *ctx,const uint8_t **raw)
{
    assert(v==&offscreen && g==generation && e==epoch && frame==scene.last_frame && effect==&fx);
    CupOpeningCameraComponents c={0};
    c.effect=&fx;
    if (!callback(ctx,&c)) return 0;
    size_t index=(size_t)239*4;
    tinted[index+0]=201;tinted[index+1]=33;tinted[index+2]=22;tinted[index+3]=11;
    *raw=tinted;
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
int main(void)
{
    camera.generation=generation;camera.epoch=epoch;
    offscreen.owner=&offscreen;offscreen.camera=&camera;offscreen.awake=&awake;offscreen.layout=&layout;
    scanout.owner=&scanout;scanout.camera=&camera;scanout.awake=&awake;scanout.layout=&layout;
    scanout.scene=&scene;scanout.bgr=scanout_pixels;
    const CupOpeningCameraPassOps ops={&pass,reserve,match,release,draw,&lease_context};
    assert(!cup_opening_camera_pass_3ds_bind(&pass,&offscreen,&scanout,&ops,
        scanout_pixels,CUP_OPENING_RT_BYTES,&unity,&cpu,&services));
    assert(cup_opening_camera_pass_3ds_bind(&pass,&offscreen,&scanout,&ops,
        source_pixels,sizeof source_pixels,&unity,&cpu,&services));
    scene.owner=&scene;scene.busy=1;scene.last_frame=1;
    assert(services.compose(&pass,generation,epoch,1,&fx,&scene.targets));
    const CupOpeningCpuTicket ticket={generation,epoch,1,0,&source,&dest,&material};
    CupOpeningMip out={0};
    assert(!cup_opening_camera_pass_3ds_source(&pass,&ticket,&dest,&out) && !out.pixels);
    assert(cup_opening_camera_pass_3ds_source(&pass,&ticket,&source,&out));
    assert(out.pixels==source_pixels && out.width==400 && out.height==240 &&
        out.pixels[0]==11 && out.pixels[1]==22 && out.pixels[2]==33 && out.pixels[3]==201);
    assert(!cup_opening_camera_pass_3ds_publish(&pass,&ticket,&pass.source));
    const CupOpeningRasterSurface image={dest_pixels,400,240,1600,sizeof dest_pixels};
    assert(cup_opening_camera_pass_3ds_publish(&pass,&ticket,&image));
    assert(services.finish(&pass,&scene.targets,1) && released==1 && displayed==1);
    assert(!cup_opening_camera_pass_3ds_source(&pass,&ticket,&source,&out));
    scene.last_frame=2;refuse=1;
    assert(!services.compose(&pass,generation,epoch,2,&fx,&scene.targets) && released==2 && displayed==1);
    scene.last_frame=3;refuse=0;
    assert(services.compose(&pass,generation,epoch,3,&fx,&scene.targets));
    ++epoch;
    assert(!services.active(&pass,&scene.targets));
    assert(!services.finish(&pass,&scene.targets,1) && released==3 && displayed==1 && drawn==3);
    return 0;
}
