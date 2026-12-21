#include <assert.h>
#include "cuphead_opening_offscreen_3ds.h"
#include "cuphead_opening_scanout.h"
#include <3ds/services/gspgpu.h>

static CupOpeningOffscreen3ds owner;
static CupOpeningCameraInstance camera;
static CupBootRendererAwakeState awake;
static CupBootRendererSetupLayout layout;
static unsigned char effect,other;
static _Alignas(128) u32 buffer[CUP_OPENING_RT_BYTES/4],vram,depth_vram;
static C3D_RenderTarget rt,alien_rt;
static int step,live=1,invalidate_fail,flush_fail,end_count,free_count;
static int changed_buffer,change_camera,ambiguous_draw;
static uint8_t top[CUP_OPENING_SCANOUT_BYTES],replacement[CUP_OPENING_SCANOUT_BYTES];
static uint8_t *back=top;
static uint32_t revision=7;
static unsigned swap_count, clear_count;
static int wide,bad_size,flush_display_fail,replace_on_flush,revise_on_flush,alias_top;
bool gfxIsWide(void) { return wide!=0; }
bool gfxIs3D(void) { return false; }
GSPGPU_FramebufferFormat gfxGetScreenFormat(gfxScreen_t screen)
{ assert(screen==GFX_TOP); return GSP_BGR8_OES; }
u8 *gfxGetFramebuffer(gfxScreen_t screen,gfx3dSide_t side,u16 *w,u16 *h)
{
    assert(screen==GFX_TOP && side==GFX_LEFT);
    *w=bad_size?239:240;
    *h=400;
    return alias_top?(u8 *)buffer:back;
}
void gfxScreenSwapBuffers(gfxScreen_t screen,bool stereo)
{ assert(screen==GFX_TOP && !stereo && owner.busy); ++swap_count; }


void *linearMemAlign(size_t size,size_t alignment)
{ assert(size==sizeof buffer && alignment==128); return buffer; }
void linearFree(void *p) { assert(p==buffer); ++free_count; }
C3D_RenderTarget *C3D_RenderTargetCreate(int w,int h,GPU_COLORBUF color,C3D_DEPTHTYPE depth)
{
    assert(w==240 && h==400 && color==GPU_RB_RGBA8 && depth.__e==GPU_RB_DEPTH24_STENCIL8);
    rt.frameBuf.colorBuf=&vram;
    rt.frameBuf.depthBuf=&depth_vram;
    rt.frameBuf.depthFmt=GPU_RB_DEPTH24_STENCIL8;
    rt.frameBuf.width=(u16)w;
    rt.frameBuf.height=(u16)h;
    rt.frameBuf.colorFmt=color;
    return &rt;
}
void C3D_FrameBufClear(C3D_FrameBuf *fb,C3D_ClearBits bits,u32 color,u32 depth)
{
    assert(fb==&rt.frameBuf && step==2 && bits==C3D_CLEAR_ALL &&
        color==0x000000ffu && depth==0x7effffffu);
    ++clear_count; step=3;
    for (size_t i=0;i<sizeof buffer/4;++i) {
        uint8_t *pix=(uint8_t *)buffer+4*i;
        pix[0]=255u; pix[1]=pix[2]=pix[3]=0;
    }
}
void C3D_RenderTargetDelete(C3D_RenderTarget *target) { assert(target==&rt && step==0); }
bool C3D_FrameBegin(u8 flags) { assert(!step && !flags); step=1; return true; }
bool C3D_FrameDrawOn(C3D_RenderTarget *target) { assert(step==1 && target==&rt); step=2; return true; }
void C3D_FrameEnd(u8 flags) { assert(step==3 && !flags); step=4; ++end_count; }
Result GSPGPU_FlushDataCache(const void *p,u32 size)
{
    if (p==buffer) {
        assert(step==4 && size==sizeof buffer);
        step=flush_fail?4:5;
        return flush_fail?-1:0;
    }
    assert(step==0 && owner.busy && p==back && size==sizeof top);
    if (replace_on_flush) back=replacement;
    if (revise_on_flush) ++revision;
    return flush_display_fail?-1:0;
}
void C3D_SyncDisplayTransfer(u32 *a,u32 in,u32 *b,u32 out,u32 flags)
{ assert(step==5 && a==&vram && b==buffer && in==GX_BUFFER_DIM(240,400) && in==out && !flags); step=6; }
Result GSPGPU_InvalidateDataCache(const void *p,u32 size)
{ assert(step==6 && p==buffer && size==sizeof buffer); step=0; return invalidate_fail?-1:0; }

int cup_opening_camera_instance_read(const CupOpeningCameraInstance *c,const CupBootRendererAwakeState *a,
    const CupBootRendererSetupLayout *l,CupOpeningCameraComponents *out)
{
    assert(c==&camera && a==&awake && l==&layout);
    if (!live) return 0;
    *out=(CupOpeningCameraComponents){&other,change_camera==2?&effect:&other,&effect};
    return 1;
}
static int draw(void *ctx,const CupOpeningCameraComponents *cam)
{
    const uint8_t *out=0;
    assert(step==2 && cam->effect==&effect);
    assert(!cup_opening_offscreen_3ds_render(&owner,2,3,9,&effect,draw,ctx,&out));
    assert(!cup_opening_offscreen_3ds_close(&owner));
    assert(!cup_opening_offscreen_3ds_device_done(&owner,2,owner.last_frame));
    step=3;
    if (change_camera==1) change_camera=2;
    if (ctx==&other) live=0;
    return ambiguous_draw?2:ctx!=&effect;
}


static CupOriginalDeviceBoot boot;
static int admitted, change_live_view;
static uint32_t camera_mask=UINT32_MAX;
int cup_original_device_boot_before_effect_camera(const CupOriginalDeviceBoot *d,
    uint32_t g,uint32_t epoch,uint32_t frame,CupDeviceBeforeEffectCamera *out)
{
    if (!admitted || d!=&boot || g!=2 || epoch!=3 || frame<6 || frame>29) return 0;
    static const CupOpeningCameraRenderAuthored authored={.clear_flags=2,
        .background={0,0,0,0x3f800000u},.viewport={0,0,0x3f800000u,0x3f800000u}};
    *out=(CupDeviceBeforeEffectCamera){&other,&effect,&other,revision,&authored,
        {.enabled=1,.culling_mask=camera_mask}};
    return 1;
}

static int draw_authored(void *context,const CupDeviceBeforeEffectCamera *cam)
{
    const uint8_t *untouched=&other;
    assert(step==2 && cam->camera==&other && cam->owner==&effect && cam->transform==&other);
    assert(!cup_opening_offscreen_3ds_render_before_effect(&owner,&boot,2,3,8,
               draw_authored,0,&untouched) && untouched==&other);
    assert(!cup_opening_offscreen_3ds_close(&owner));
    step=3;
    if (context==&other) ++revision;
    if (change_live_view) camera_mask^=1u;
    if (changed_buffer==1) owner.target=&alien_rt;
    if (changed_buffer==2) owner.linear=(u32 *)(void *)replacement;
    if (changed_buffer==3) rt.frameBuf.colorBuf=&depth_vram;
    if (changed_buffer==4) rt.frameBuf.depthBuf=&vram;
    return context==&effect?2:1;
}

static unsigned observe_mode;
static int observe_clear(void *context,const CupOpeningPreEffectScope3ds *scope,
    CupOpeningObservedPreEffectClear3ds *out)
{
    assert(context==&other && owner.busy && !step && scope->camera.camera==&other);
    assert(!cup_opening_offscreen_3ds_present_observed_clear(&owner,&boot,
        scope->generation,scope->epoch,scope->frame,observe_clear,context));
    *out=(CupOpeningObservedPreEffectClear3ds){.scope=*scope,.proof=CUP_OPENING_CLEAR_PROOF,
        .viewport={0,0,0x3f800000u,0x3f800000u},.clear_flags=2,.rgba8={0,0,0,255},
        .stencil=0x7e,.native_depth=CUP_OPENING_D24_NATIVE_MAX};
    if (observe_mode==1) out->proof&=~CUP_OPENING_CLEAR_NO_GUI_OR_FLARES;
    if (observe_mode==2) ++out->scope.frame;
    if (observe_mode==3) out->rgba8[1]=1;
    if (observe_mode==4) out->viewport[2]=0x3f000000u;
    if (observe_mode==5) out->native_depth=0;
    if (observe_mode==6) ++revision;
    if (observe_mode==7) out->target_display=1;
    if (observe_mode==10) camera_mask^=1u;
    if (observe_mode==11) out->scope.camera.live_view.fov^=1u;
    if (observe_mode==8) out->proof&=~CUP_OPENING_CLEAR_NO_INJECTED_COMMANDS;
    return observe_mode==9?0:1;
}

static unsigned settlement;
static int settle_authored(void *ctx,uint32_t generation,uint32_t frame)
{
    assert(!ctx && generation==2 && (frame==25 || frame==26 || frame==27 || frame==28));
    assert(cup_opening_offscreen_3ds_device_done(&owner,generation,frame));
    assert(!cup_opening_offscreen_3ds_device_done(&owner,generation,frame-1));
    assert(!cup_opening_offscreen_3ds_drain(&owner) && !cup_opening_offscreen_3ds_close(&owner));
    ++settlement;
    if (frame==26) ++revision;
    if (frame==28) camera_mask^=1u;
    return frame!=25;
}

int main(void)
{
    const uint8_t *raw=&other;
    camera.generation=2;
    camera.epoch=3;
    assert(cup_opening_offscreen_3ds_open(&owner,&camera,&awake,&layout));
    assert(!cup_opening_offscreen_3ds_render(&owner,2,4,1,&effect,draw,0,&raw) && raw==&other);
    assert(!cup_opening_offscreen_3ds_render(&owner,2,3,1,&other,draw,0,&raw) && !end_count);
    assert(cup_opening_offscreen_3ds_render(&owner,2,3,1,&effect,draw,0,&raw));
    assert(raw==(const uint8_t *)buffer && end_count==1);
    assert(cup_opening_offscreen_3ds_device_done(&owner,2,1));
    assert(!cup_opening_offscreen_3ds_device_done(&owner,3,1));
    assert(!cup_opening_offscreen_3ds_device_done(&owner,2,2));
    CupOpeningOffscreen3ds copy=owner;
    assert(!cup_opening_offscreen_3ds_device_done(&copy,2,1));
    raw=&other;
    assert(!cup_opening_offscreen_3ds_render(&owner,2,3,1,&effect,draw,0,&raw) && raw==&other);
    invalidate_fail=1;
    assert(!cup_opening_offscreen_3ds_render(&owner,2,3,2,&effect,draw,0,&raw) && raw==&other);
    assert(cup_opening_offscreen_3ds_device_done(&owner,2,2));
    assert(!cup_opening_offscreen_3ds_device_done(&owner,2,1));
    invalidate_fail=0;
    assert(!cup_opening_offscreen_3ds_render(&owner,2,3,3,&effect,draw,&effect,&raw) && raw==&other);
    assert(cup_opening_offscreen_3ds_device_done(&owner,2,3));
    flush_fail=1;
    assert(!cup_opening_offscreen_3ds_render(&owner,2,3,4,&effect,draw,0,&raw) && raw==&other);
    assert(!cup_opening_offscreen_3ds_device_done(&owner,2,4));
    assert(!cup_opening_offscreen_3ds_device_done(&owner,2,3));
    assert(owner.pending_frame==4 && !cup_opening_offscreen_3ds_close(&owner));
    assert(!cup_opening_offscreen_3ds_render(&owner,2,3,5,&effect,draw,0,&raw) && end_count==4);
    assert(!cup_opening_offscreen_3ds_drain(&owner) && owner.pending_frame==4);
    flush_fail=0;
    assert(cup_opening_offscreen_3ds_drain(&owner) && !owner.pending_frame);
    assert(cup_opening_offscreen_3ds_device_done(&owner,2,4) && raw==&other);
    assert(!cup_opening_offscreen_3ds_drain(&owner));
    /* A successful retirement has no CPU view; model the next frame begin
       after the completed transfer, without invalidating or using its bytes. */
    assert(step==6);
    step=0;
    assert(!cup_opening_offscreen_3ds_render(&owner,2,3,5,&effect,draw,&other,&raw) && raw==&other);
    assert(step==0 && end_count==5 && cup_opening_offscreen_3ds_device_done(&owner,2,5));
    assert(!cup_opening_offscreen_3ds_render_before_effect(&owner,&boot,2,3,6,
               draw_authored,0,&raw) && raw==&other && end_count==5);
    admitted=1;
    assert(cup_opening_offscreen_3ds_render_before_effect(&owner,&boot,2,3,6,
               draw_authored,0,&raw) && raw==(const uint8_t *)buffer);
    assert(cup_opening_offscreen_3ds_device_done(&owner,2,6));
    raw=&other;
    assert(!cup_opening_offscreen_3ds_render_before_effect(&owner,&boot,2,3,7,
               draw_authored,&other,&raw) && raw==&other && end_count==7);
    assert(cup_opening_offscreen_3ds_device_done(&owner,2,7));
    assert(!cup_opening_offscreen_3ds_render_before_effect(&owner,&boot,2,3,8,
               draw_authored,&effect,&raw) && raw==&other && end_count==8);
    flush_fail=1;
    assert(!cup_opening_offscreen_3ds_render_before_effect(&owner,&boot,2,3,9,
               draw_authored,0,&raw) && raw==&other && owner.pending_frame==9);
    assert(!cup_opening_offscreen_3ds_close(&owner));
    flush_fail=0;
    assert(cup_opening_offscreen_3ds_drain(&owner) && raw==&other);
    assert(cup_opening_offscreen_3ds_device_done(&owner,2,9));
    step=0;
    /* The transfer mock keeps these ABGR readback bytes; verify every pixel
       including both ends of the rotated frame, and never copy the alpha. */
    for (size_t i=0;i<sizeof buffer/4;++i) {
        uint8_t *pix=(uint8_t *)buffer+4*i;
        pix[0]=255u;
        for (unsigned k=1;k<4;++k) pix[k]=(uint8_t)(i*17u+k*71u);
    }
    wide=1;
    assert(!cup_opening_offscreen_3ds_present_before_effect(&owner,&boot,2,3,10,draw_authored,0) &&
           !swap_count && end_count==9);
    wide=0;
    bad_size=1;
    assert(!cup_opening_offscreen_3ds_present_before_effect(&owner,&boot,2,3,10,draw_authored,0) &&
           !swap_count && end_count==9);
    bad_size=0;
    assert(cup_opening_offscreen_3ds_present_before_effect(&owner,&boot,2,3,10,draw_authored,0) && swap_count==1);
    for (size_t i=0;i<sizeof top/3;++i)
        for (unsigned k=0;k<3;++k) assert(top[3*i+k]==(uint8_t)(i*17u+(k+1u)*71u));
    assert(!cup_opening_offscreen_3ds_present_before_effect(&owner,&boot,2,3,10,draw_authored,0) && swap_count==1);
    replace_on_flush=1;
    assert(!cup_opening_offscreen_3ds_present_before_effect(&owner,&boot,2,3,11,draw_authored,0) && swap_count==1);
    replace_on_flush=0;
    revise_on_flush=1;
    assert(!cup_opening_offscreen_3ds_present_before_effect(&owner,&boot,2,3,12,draw_authored,0) && swap_count==1);
    revise_on_flush=0;
    flush_display_fail=1;
    assert(!cup_opening_offscreen_3ds_present_before_effect(&owner,&boot,2,3,13,draw_authored,0) && swap_count==1);
    flush_display_fail=0;
    alias_top=1;
    assert(!cup_opening_offscreen_3ds_present_before_effect(&owner,&boot,2,3,14,draw_authored,0) && swap_count==1);
    alias_top=0;
    assert(!cup_opening_offscreen_3ds_present_before_effect(&owner,&boot,2,3,15,draw_authored,&other) && swap_count==1);
    assert(cup_opening_offscreen_3ds_present_before_effect(&owner,&boot,2,3,16,draw_authored,0) && swap_count==2);
    const int frames=end_count;
    for (observe_mode=1;observe_mode<=11;++observe_mode) {
        assert(!cup_opening_offscreen_3ds_present_observed_clear(&owner,&boot,2,3,17,observe_clear,&other));
        assert(swap_count==2 && end_count==frames && !clear_count && !owner.busy);
    }
    observe_mode=0;
    assert(cup_opening_offscreen_3ds_present_observed_clear(&owner,&boot,2,3,17,observe_clear,&other));
    assert(swap_count==3 && end_count==frames+1 && clear_count==1);
    for (size_t k=0;k<sizeof top;++k) assert(back[k]==0);
    assert(!cup_opening_offscreen_3ds_present_observed_clear(&owner,&boot,2,3,17,observe_clear,&other));
    raw=&other;
    for (changed_buffer=1;changed_buffer<=4;++changed_buffer) {
        const uint32_t frame=17u+(uint32_t)changed_buffer;
        assert(!cup_opening_offscreen_3ds_present_before_effect(&owner,&boot,2,3,frame,draw_authored,0));
        assert(step==4 && swap_count==3 && owner.pending_frame==frame &&
            !cup_opening_offscreen_3ds_device_done(&owner,2,frame) &&
            !cup_opening_offscreen_3ds_drain(&owner) && !cup_opening_offscreen_3ds_close(&owner));
        owner.target=&rt;
        owner.linear=buffer;
        rt.frameBuf.colorBuf=&vram;
        rt.frameBuf.depthBuf=&depth_vram;
        assert(cup_opening_offscreen_3ds_drain(&owner) && step==6 &&
            cup_opening_offscreen_3ds_device_done(&owner,2,frame) && raw==&other);
        step=0;
    }
    changed_buffer=0;
    change_camera=1;
    live=1;
    assert(!cup_opening_offscreen_3ds_render(&owner,2,3,22,&effect,draw,0,&raw) && raw==&other);
    assert(change_camera==2 && cup_opening_offscreen_3ds_device_done(&owner,2,22));
    change_camera=0;
    assert(cup_opening_offscreen_3ds_render(&owner,2,3,23,&effect,draw,0,&raw) && raw==(const uint8_t *)buffer);
    ambiguous_draw=1;
    raw=&other;
    assert(!cup_opening_offscreen_3ds_render(&owner,2,3,24,&effect,draw,0,&raw) &&
        raw==&other && cup_opening_offscreen_3ds_device_done(&owner,2,24));
    assert(!cup_opening_offscreen_3ds_present_before_effect_fenced(&owner,&boot,2,3,25,draw_authored,0,0));
    assert(!cup_opening_offscreen_3ds_present_before_effect_fenced(&owner,&boot,2,3,25,draw_authored,settle_authored,0));
    assert(settlement==1 && swap_count==3);
    assert(!cup_opening_offscreen_3ds_present_before_effect_fenced(&owner,&boot,2,3,26,draw_authored,settle_authored,0));
    assert(settlement==2 && swap_count==3);
    assert(cup_opening_offscreen_3ds_present_before_effect_fenced(&owner,&boot,2,3,27,draw_authored,settle_authored,0));
    assert(settlement==3 && swap_count==4);
    const uint32_t stable_revision=revision;
    assert(!cup_opening_offscreen_3ds_present_before_effect_fenced(&owner,&boot,2,3,28,draw_authored,settle_authored,0));
    assert(settlement==4 && swap_count==4 && revision==stable_revision);
    change_live_view=1;
    raw=&other;
    assert(!cup_opening_offscreen_3ds_render_before_effect(&owner,&boot,2,3,29,draw_authored,0,&raw) &&
        raw==&other && revision==stable_revision && cup_opening_offscreen_3ds_device_done(&owner,2,29));
    assert(cup_opening_offscreen_3ds_close(&owner) && free_count==1);
    assert(!cup_opening_offscreen_3ds_close(&owner));
    assert(!cup_opening_offscreen_3ds_device_done(&owner,2,5));
    return 0;
}
