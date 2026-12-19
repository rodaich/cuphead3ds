#include <3ds/types.h>
#include <3ds/gfx.h>
#include <3ds/services/gspgpu.h>
#include <assert.h>
#include "cuphead_opening_scanout_3ds.h"

static uint8_t pixels[CUP_OPENING_SCANOUT_W*CUP_OPENING_SCANOUT_H*4u],staging[CUP_OPENING_SCANOUT_BYTES],
               top[CUP_OPENING_SCANOUT_BYTES];
static uint8_t raw[CUP_OPENING_SCANOUT_RGBA_BYTES],padded[1616u*240u];
static unsigned char camera,fx,src,dst,mat;
static uint32_t g=1,epoch=2,swaps,flushes,format_ok=1,flush_ok=1,camera_live=1,revision=1,invalidate_flush;
static CupOpeningSceneFrame scene;
static CupOpeningCameraInstance instance;
static CupBootRendererAwakeState awake;
static CupBootRendererSetupLayout layout;
static CupOpeningScanout3ds out;
uint32_t cup_rt_generation(void) { return g; }
uint32_t cup_u_scene_membership_world_epoch(uint32_t x) { return x==g?epoch:0; }
uint32_t cup_u_scene_membership_world_revision(uint32_t x) { return x==g?revision:0; }
int cup_opening_camera_instance_read(const CupOpeningCameraInstance *i,const CupBootRendererAwakeState *a,
    const CupBootRendererSetupLayout *l,CupOpeningCameraComponents *x)
{
    if (i!=&instance || a!=&awake || l!=&layout || !camera_live) return 0;
    *x=(CupOpeningCameraComponents){&camera,&camera,&fx};
    return 1;
}
GSPGPU_FramebufferFormat gfxGetScreenFormat(gfxScreen_t s)
{ assert(s==GFX_TOP); return format_ok?GSP_BGR8_OES:GSP_RGB565_OES; }
bool gfxIsWide(void) { return false; }
bool gfxIs3D(void) { return false; }
u8 *gfxGetFramebuffer(gfxScreen_t s,gfx3dSide_t side,u16 *w,u16 *h)
{ assert(s==GFX_TOP && side==GFX_LEFT); *w=240; *h=400; return top; }
Result GSPGPU_FlushDataCache(const void *p,u32 bytes)
{ assert(p==top && bytes==sizeof top); ++flushes; if (invalidate_flush) ++revision; return flush_ok?0:-1; }
void gfxScreenSwapBuffers(gfxScreen_t s,bool stereo)
{ assert(s==GFX_TOP && !stereo); ++swaps; }

static CupOpeningCpuTicket frame(uint32_t id)
{
    scene.last_frame=id;
    scene.frame_revision=revision;
    scene.targets=(CupOpeningSceneTargets){g,epoch,id,&fx,&src,&dst};
    return (CupOpeningCpuTicket){g,epoch,id,1,&src,&dst,&mat};
}
static void write_pixel(uint32_t x,uint32_t y,uint8_t r,uint8_t b)
{
    uint8_t *p=pixels+(y*400u+x)*4u;
    p[0]=r; p[1]=23; p[2]=b; p[3]=89;
}
static void unpack_fixture(void)
{
    for (uint32_t row=0;row<400u;++row)
        for (uint32_t col=0;col<240u;++col) {
            uint8_t *p=raw+(row*240u+col)*4u;
            p[0]=89; p[1]=(uint8_t)col; p[2]=(uint8_t)(row>>8); p[3]=(uint8_t)row;
        }
    CupOpeningRasterSurface s={padded,400,240,1616,sizeof padded};
    padded[1600]=255;
    assert(!cup_opening_unpack_tilted_gx(raw,sizeof raw-1,&s));
    s.bytes=1616u*239u+1599u;
    assert(!cup_opening_unpack_tilted_gx(raw,sizeof raw,&s) && !padded[0]);
    s.bytes=sizeof padded;
    CupOpeningRasterSurface alias={raw,400,240,1600,sizeof raw};
    assert(!cup_opening_unpack_tilted_gx(raw,sizeof raw,&alias));
    assert(cup_opening_unpack_tilted_gx(raw,sizeof raw,&s));
    for (uint32_t y=0;y<240u;++y)
        for (uint32_t x=0;x<400u;++x) {
            const uint8_t *p=padded+y*1616u+x*4u;
            assert(p[0]==(uint8_t)x && p[1]==(x>>8) && p[2]==239u-y && p[3]==89);
        }
    assert(padded[1600]==255);
}
static void identity_fixture(void)
{
    CupOpeningRasterSurface a={raw,400,240,1600,sizeof raw};
    CupOpeningRasterSurface b={pixels,400,240,1600,sizeof pixels};
    for (size_t i=0;i<sizeof raw;++i) raw[i]=(uint8_t)(i^(i>>7));
    for (unsigned i=0;i<5;++i)
        assert(!cup_opening_copy_identity_rgba(&a,&b,CUP_OPENING_PLAIN_PROOF^(1u<<i)));
    assert(!pixels[0] && !pixels[1] && !pixels[2] && !pixels[3]);
    assert(!cup_opening_copy_identity_rgba(&a,&a,CUP_OPENING_PLAIN_PROOF));
    ++b.stride;
    assert(!cup_opening_copy_identity_rgba(&a,&b,CUP_OPENING_PLAIN_PROOF));
    --b.stride;
    assert(cup_opening_copy_identity_rgba(&a,&b,CUP_OPENING_PLAIN_PROOF));
    for (size_t i=0;i<sizeof raw;++i) {
        assert(raw[i]==pixels[i]);
        pixels[i]=0;
    }
}
int main(void)
{
    unpack_fixture();
    identity_fixture();
    scene.owner=&scene;
    scene.busy=1;
    assert(cup_opening_scanout_3ds_bind(&out,&scene,&instance,&awake,&layout,staging,sizeof staging));
    CupOpeningRasterSurface surface={pixels,400,240,1600,sizeof pixels};
    write_pixel(0,239,1,2);
    write_pixel(0,0,3,4);
    write_pixel(399,0,5,6);
    CupOpeningCpuTicket t=frame(1);
    const CupOpeningSceneTargets *targets=&scene.targets;
    assert(!cup_opening_pack_bgr_top(&surface,pixels,sizeof staging));
    assert(cup_opening_scanout_3ds_stage(&out,&t,&surface) && !swaps && !flushes);
    assert(!cup_opening_scanout_3ds_stage(&out,&t,&surface));
    assert(cup_opening_scanout_3ds_finish(&out,targets,0) && !swaps && !flushes);
    t=frame(2);
    assert(cup_opening_scanout_3ds_stage(&out,&t,&surface));
    assert(cup_opening_scanout_3ds_finish(&out,targets,1) && swaps==1 && flushes==1);
    assert(top[0]==2 && top[1]==23 && top[2]==1);
    assert(top[3u*239u]==4 && top[3u*239u+2u]==3);
    assert(top[sizeof top-3u]==6 && top[sizeof top-1u]==5);
    assert(!cup_opening_scanout_3ds_finish(&out,targets,1) && swaps==1);
    t=frame(3);
    assert(cup_opening_scanout_3ds_stage(&out,&t,&surface));
    camera_live=0;
    assert(!cup_opening_scanout_3ds_finish(&out,targets,1) && swaps==1 && flushes==1);
    camera_live=1;
    t=frame(4);
    assert(cup_opening_scanout_3ds_stage(&out,&t,&surface));
    format_ok=0;
    assert(!cup_opening_scanout_3ds_finish(&out,targets,1) && swaps==1 && flushes==1);
    format_ok=1; flush_ok=0;
    t=frame(5);
    assert(cup_opening_scanout_3ds_stage(&out,&t,&surface));
    assert(!cup_opening_scanout_3ds_finish(&out,targets,1) && swaps==1 && flushes==2);
    t=frame(6);flush_ok=1;
    const CupOpeningSceneTargets copied=*targets;
    assert(!cup_opening_scanout_3ds_stage_plain(&out,&copied,&surface));
    assert(cup_opening_scanout_3ds_stage_plain(&out,targets,&surface) && swaps==1);
    assert(!cup_opening_scanout_3ds_stage(&out,&t,&surface)); /* never mix the two paths */
    assert(cup_opening_scanout_3ds_finish(&out,targets,1) && swaps==2 && flushes==3);
    t=frame(7);
    assert(cup_opening_scanout_3ds_stage(&out,&t,&surface));
    ++revision;
    assert(!cup_opening_scanout_3ds_finish(&out,targets,1) && swaps==2 && flushes==3);
    t=frame(8);invalidate_flush=1;
    assert(cup_opening_scanout_3ds_stage(&out,&t,&surface));
    assert(!cup_opening_scanout_3ds_finish(&out,targets,1) && swaps==2 && flushes==4);
    t=frame(9);invalidate_flush=0;
    assert(cup_opening_scanout_3ds_stage(&out,&t,&surface));
    assert(cup_opening_scanout_3ds_finish(&out,targets,1) && swaps==3 && flushes==5);
}
