#include "cuphead_opening_offscreen_3ds.h"
#include "cuphead_opening_scanout.h"
#include <3ds/allocator/linear.h>
#include <3ds/result.h>
#include <3ds/services/gspgpu.h>

int cup_opening_offscreen_3ds_open(CupOpeningOffscreen3ds *s,
    const CupOpeningCameraInstance *camera,const CupBootRendererAwakeState *awake,
    const CupBootRendererSetupLayout *layout)
{
    if (!s || s->owner || !camera || !awake || !layout) return 0;
    u32 *linear=linearMemAlign(CUP_OPENING_RT_BYTES,128);
    if (!linear) return 0;
    C3D_RenderTarget *target=C3D_RenderTargetCreate(CUP_OPENING_RT_WIDTH,
        CUP_OPENING_RT_HEIGHT,GPU_RB_RGBA8,GPU_RB_DEPTH24_STENCIL8);
    if (!target) { linearFree(linear); return 0; }
    *s=(CupOpeningOffscreen3ds){.owner=s,.camera=camera,.awake=awake,.layout=layout,
        .target=target,.linear=linear};
    return 1;
}

int cup_opening_offscreen_3ds_close(CupOpeningOffscreen3ds *s)
{
    if (!s || s->owner!=s || s->busy || s->pending_frame) return 0;
    C3D_RenderTargetDelete(s->target);
    linearFree(s->linear);
    *s=(CupOpeningOffscreen3ds){0};
    return 1;
}

static int current(const CupOpeningOffscreen3ds *s,uint32_t generation,uint32_t epoch,
    const unsigned char *effect,CupOpeningCameraComponents *cam)
{
    return generation && epoch && effect && s->camera->generation==generation &&
        s->camera->epoch==epoch &&
        cup_opening_camera_instance_read(s->camera,s->awake,s->layout,cam) &&
        cam->effect==effect;
}

static CupOpeningOffscreenBuffers3ds buffers(const CupOpeningOffscreen3ds *s)
{
    const C3D_RenderTarget *target=s->target;
    return (CupOpeningOffscreenBuffers3ds){s->target,s->linear,
        target?target->frameBuf.colorBuf:NULL,target?target->frameBuf.depthBuf:NULL};
}

static int same_buffers(const CupOpeningOffscreen3ds *s,const CupOpeningOffscreenBuffers3ds *b)
{
    const C3D_RenderTarget *target=b->target;
    return target && s->target==target && b->linear && s->linear==b->linear &&
        !((uintptr_t)b->linear&127u) && !target->linked &&
        b->color && b->depth && b->color!=b->depth &&
        b->color!=b->linear && b->depth!=b->linear &&
        target->frameBuf.colorBuf==b->color && target->frameBuf.depthBuf==b->depth &&
        target->frameBuf.width==CUP_OPENING_RT_WIDTH && target->frameBuf.height==CUP_OPENING_RT_HEIGHT &&
        target->frameBuf.colorFmt==GPU_RB_RGBA8 && target->frameBuf.depthFmt==GPU_RB_DEPTH24_STENCIL8;
}

static int transfer(C3D_RenderTarget *target,u32 *linear)
{
    if (!target || target->linked || !target->frameBuf.colorBuf ||
        target->frameBuf.width!=CUP_OPENING_RT_WIDTH ||
        target->frameBuf.height!=CUP_OPENING_RT_HEIGHT ||
        target->frameBuf.colorFmt!=GPU_RB_RGBA8 || !linear ||
        ((uintptr_t)linear&127u) ||
        R_FAILED(GSPGPU_FlushDataCache(linear,CUP_OPENING_RT_BYTES))) return 0;
    u32 dim=GX_BUFFER_DIM(CUP_OPENING_RT_WIDTH,CUP_OPENING_RT_HEIGHT);
    C3D_SyncDisplayTransfer((u32 *)target->frameBuf.colorBuf,dim,linear,dim,
        GX_TRANSFER_OUT_TILED(0)|GX_TRANSFER_IN_FORMAT(GX_TRANSFER_FMT_RGBA8)|
        GX_TRANSFER_OUT_FORMAT(GX_TRANSFER_FMT_RGBA8)|GX_TRANSFER_SCALING(GX_TRANSFER_SCALE_NO));
    return 1;
}

int cup_opening_offscreen_3ds_readback(C3D_RenderTarget *target,u32 *linear)
{
    return transfer(target,linear) &&
        R_SUCCEEDED(GSPGPU_InvalidateDataCache(linear,CUP_OPENING_RT_BYTES));
}

static int retire_transfer(CupOpeningOffscreen3ds *s)
{
    const CupOpeningOffscreenBuffers3ds b=s->borrowed;
    if (!s->pending_frame || !same_buffers(s,&b) ||
        !transfer(b.target,b.linear) || !same_buffers(s,&b)) return 0;
    s->completed_frame=s->pending_frame;
    s->pending_frame=0;
    s->borrowed=(CupOpeningOffscreenBuffers3ds){0};
    return 1;
}

int cup_opening_offscreen_3ds_drain(CupOpeningOffscreen3ds *s)
{
    if (!s || s->owner!=s || s->busy || !s->pending_frame) return 0;
    s->busy=1;
    const int done=retire_transfer(s);
    s->busy=0;
    return done;
}

bool cup_opening_offscreen_3ds_device_done(void *context,uint32_t generation,uint64_t frame)
{
    const CupOpeningOffscreen3ds *s=context;
    return s && s->owner==s && (!s->busy || s->busy==2u) && !s->pending_frame &&
        generation && generation==s->generation &&
        frame && frame==s->completed_frame;
}

int cup_opening_offscreen_3ds_render(CupOpeningOffscreen3ds *s,uint32_t generation,
    uint32_t epoch,uint32_t frame,const unsigned char *effect,
    CupOpeningOffscreenDraw draw,void *context,const uint8_t **raw)
{
    CupOpeningCameraComponents cam,verified;
    if (!s || s->owner!=s || s->busy || s->pending_frame || !draw || !raw || !frame ||
        (s->generation==generation && frame<=s->last_frame) ||
        !current(s,generation,epoch,effect,&cam)) return 0;
    const CupOpeningOffscreenBuffers3ds b=buffers(s);
    if (!same_buffers(s,&b)) return 0;
    s->busy=1;
    int ok=0;
    if (!C3D_FrameBegin(0)) goto end;
    s->generation=generation;
    s->last_frame=frame;
    s->completed_frame=0;
    const int bound=C3D_FrameDrawOn(b.target);
    if (bound) {
        s->pending_frame=frame;
        s->borrowed=b;
    }
    const int drew=bound && draw(context,&cam)==1;
    C3D_FrameEnd(0);
    /* Citro3D's outside-frame synchronous transfer waits for the prior
     * command queue before the transfer. FrameEnd alone is not a fence.
     * Drain even a rejected draw, which may have queued a partial pass. */
    if (!retire_transfer(s)) goto end;
    if (R_FAILED(GSPGPU_InvalidateDataCache(b.linear,CUP_OPENING_RT_BYTES)) ||
        !drew || !same_buffers(s,&b) || !current(s,generation,epoch,effect,&verified) ||
        verified.camera!=cam.camera || verified.renderer_camera!=cam.renderer_camera) goto end;
    *raw=(const uint8_t *)b.linear;
    ok=1;
end:
    s->busy=0;
    return ok;
}

static int same_camera_scope(const CupDeviceBeforeEffectCamera *a,const CupDeviceBeforeEffectCamera *b)
{
    const CupCameraAuthoredState *x=&a->live_view,*y=&b->live_view;
    return a->camera==b->camera && a->owner==b->owner &&
        a->transform==b->transform && a->revision==b->revision && a->authored==b->authored &&
        x->enabled==y->enabled && x->orthographic==y->orthographic &&
        x->orthographic_size==y->orthographic_size && x->fov==y->fov &&
        x->near_clip==y->near_clip && x->far_clip==y->far_clip &&
        x->depth==y->depth && x->culling_mask==y->culling_mask;
}

int cup_opening_offscreen_3ds_render_before_effect(CupOpeningOffscreen3ds *s,
    const CupOriginalDeviceBoot *boot,uint32_t generation,uint32_t epoch,uint32_t frame,
    CupOpeningBeforeEffectDraw draw,void *context,const uint8_t **raw)
{
    CupDeviceBeforeEffectCamera camera,verified;
    if (!s || s->owner!=s || s->busy || s->pending_frame || !draw || !raw ||
        (s->generation==generation && frame<=s->last_frame) ||
        !cup_original_device_boot_before_effect_camera(boot,generation,epoch,frame,&camera)) return 0;
    const CupOpeningOffscreenBuffers3ds b=buffers(s);
    if (!same_buffers(s,&b)) return 0;
    s->busy=1;
    int ok=0;
    if (!C3D_FrameBegin(0)) goto end;
    s->generation=generation;
    s->last_frame=frame;
    s->completed_frame=0;
    const int bound=C3D_FrameDrawOn(b.target);
    if (bound) {
        s->pending_frame=frame;
        s->borrowed=b;
    }
    const int drew=bound && draw(context,&camera)==1;
    C3D_FrameEnd(0);
    if (!retire_transfer(s)) goto end;
    if (R_FAILED(GSPGPU_InvalidateDataCache(b.linear,CUP_OPENING_RT_BYTES)) || !drew || !same_buffers(s,&b) ||
        !cup_original_device_boot_before_effect_camera(boot,generation,epoch,frame,&verified) ||
        !same_camera_scope(&verified,&camera)) goto end;
    *raw=(const uint8_t *)b.linear;
    ok=1;
end:
    s->busy=0;
    return ok;
}

static uint8_t *top_mono_bgr(void)
{
    if (gfxGetScreenFormat(GFX_TOP)!=GSP_BGR8_OES || gfxIsWide() || gfxIs3D()) return NULL;
    u16 w=0,h=0;
    uint8_t *fb=gfxGetFramebuffer(GFX_TOP,GFX_LEFT,&w,&h);
    return w==CUP_OPENING_SCANOUT_H && h==CUP_OPENING_SCANOUT_W?fb:NULL;
}

static int current_readback(const CupOpeningOffscreen3ds *s,const CupOriginalDeviceBoot *boot,
    uint32_t g,uint32_t epoch,uint32_t frame,const CupDeviceBeforeEffectCamera *camera,
    const CupOpeningOffscreenBuffers3ds *b)
{
    CupDeviceBeforeEffectCamera verified;
    return s->owner==s && s->busy==1 && s->generation==g && s->last_frame==frame &&
        s->completed_frame==frame && !s->pending_frame && same_buffers(s,b) &&
        cup_original_device_boot_before_effect_camera(boot,g,epoch,frame,&verified) &&
        same_camera_scope(camera,&verified);
}

static int present_before_effect(CupOpeningOffscreen3ds *s,
    const CupOriginalDeviceBoot *boot,uint32_t g,uint32_t epoch,uint32_t frame,
    CupOpeningBeforeEffectDraw draw,CupOpeningBeforeEffectSettle settle,void *context)
{
    const uint8_t *raw=NULL;
    CupDeviceBeforeEffectCamera camera;
    if (!s || s->owner!=s || s->busy || s->pending_frame ||
        !cup_original_device_boot_before_effect_camera(boot,g,epoch,frame,&camera) ||
        !top_mono_bgr()) return 0;
    const CupOpeningOffscreenBuffers3ds snapshot=buffers(s);
    if (!same_buffers(s,&snapshot) ||
        !cup_opening_offscreen_3ds_render_before_effect(s,boot,g,epoch,frame,draw,context,&raw)) return 0;
    s->busy=1;
    if (settle) {
        if (!current_readback(s,boot,g,epoch,frame,&camera,&snapshot)) {
            s->busy=0;
            return 0;
        }
        /* Expose only the completed frame fence to the borrower. Rendering,
           draining and closing are still excluded while it settles. */
        s->busy=2u;
        const int retired=settle(context,g,frame);
        if (retired!=1 || s->busy!=2u) {
            s->busy=0;
            return 0;
        }
        s->busy=1;
    }
    int ok=0;
    uint8_t *fb=top_mono_bgr();
    const uintptr_t a=(uintptr_t)raw,b=(uintptr_t)fb;
    if (raw==(const uint8_t *)s->linear && fb &&
        CUP_OPENING_RT_BYTES<=UINTPTR_MAX-a && CUP_OPENING_SCANOUT_BYTES<=UINTPTR_MAX-b &&
        (a+CUP_OPENING_RT_BYTES<=b || b+CUP_OPENING_SCANOUT_BYTES<=a) &&
        current_readback(s,boot,g,epoch,frame,&camera,&snapshot)) {
        /* GX and libctru use the same physical rotated order. Drop only A. */
        for (size_t i=0;i<CUP_OPENING_SCANOUT_W*CUP_OPENING_SCANOUT_H;++i) {
            fb[3*i]=raw[4*i+1];
            fb[3*i+1]=raw[4*i+2];
            fb[3*i+2]=raw[4*i+3];
        }
        if (R_SUCCEEDED(GSPGPU_FlushDataCache(fb,CUP_OPENING_SCANOUT_BYTES)) &&
            top_mono_bgr()==fb && current_readback(s,boot,g,epoch,frame,&camera,&snapshot)) {
            gfxScreenSwapBuffers(GFX_TOP,false);
            ok=1;
        }
    }
    s->busy=0;
    return ok;
}

__attribute__((noinline))
int cup_opening_offscreen_3ds_present_before_effect(CupOpeningOffscreen3ds *s,
    const CupOriginalDeviceBoot *boot,uint32_t g,uint32_t e,uint32_t f,
    CupOpeningBeforeEffectDraw draw,void *ctx)
{
    return present_before_effect(s,boot,g,e,f,draw,NULL,ctx);
}

int cup_opening_offscreen_3ds_present_before_effect_fenced(CupOpeningOffscreen3ds *s,
    const CupOriginalDeviceBoot *boot,uint32_t g,uint32_t e,uint32_t f,
    CupOpeningBeforeEffectDraw draw,CupOpeningBeforeEffectSettle settle,void *ctx)
{
    return settle && present_before_effect(s,boot,g,e,f,draw,settle,ctx);
}

typedef struct {
    CupOpeningPreEffectScope3ds scope;
    CupOpeningOffscreen3ds *offscreen;
    C3D_RenderTarget *target;
    const void *color_buffer,*depth_buffer;
    uint32_t color,depth;
} ObservedClearSubmission;

static int clear_target_current(const ObservedClearSubmission *draw)
{
    const C3D_RenderTarget *target=draw->target;
    return target && draw->offscreen->target==target && !target->linked &&
        draw->color_buffer && draw->depth_buffer && draw->color_buffer!=draw->depth_buffer &&
        target->frameBuf.colorBuf==draw->color_buffer && target->frameBuf.depthBuf==draw->depth_buffer &&
        target->frameBuf.width==CUP_OPENING_RT_WIDTH && target->frameBuf.height==CUP_OPENING_RT_HEIGHT &&
        target->frameBuf.colorFmt==GPU_RB_RGBA8 && target->frameBuf.depthFmt==GPU_RB_DEPTH24_STENCIL8;
}

static int submit_observed_clear(void *opaque,const CupDeviceBeforeEffectCamera *camera)
{
    const ObservedClearSubmission *draw=opaque;
    const CupOpeningOffscreen3ds *s=draw->offscreen;
    if (!same_camera_scope(camera,&draw->scope.camera) || s->owner!=s || !s->busy ||
        s->generation!=draw->scope.generation || s->pending_frame!=draw->scope.frame ||
        s->last_frame!=draw->scope.frame || !clear_target_current(draw)) return 0;
    C3D_RenderTargetClear(draw->target,C3D_CLEAR_ALL,draw->color,draw->depth);
    return 1;
}

int cup_opening_offscreen_3ds_present_observed_clear(CupOpeningOffscreen3ds *s,
    const CupOriginalDeviceBoot *boot,uint32_t g,uint32_t e,uint32_t f,
    CupOpeningObservePreEffectClear3ds observe,void *context)
{
    if (!s || s->owner!=s || s->busy || s->pending_frame || !s->target || !observe ||
        (s->generation==g && f<=s->last_frame)) return 0;
    ObservedClearSubmission draw={.scope={.generation=g,.epoch=e,.frame=f},.offscreen=s,
        .target=s->target,.color_buffer=s->target->frameBuf.colorBuf,.depth_buffer=s->target->frameBuf.depthBuf};
    if (!clear_target_current(&draw) ||
        !cup_original_device_boot_before_effect_camera(boot,g,e,f,&draw.scope.camera)) return 0;
    const CupOpeningCameraRenderAuthored *authored=draw.scope.camera.authored;
    /* Supported startup subset only: full viewport, solid color and default
       display. Live observer must corroborate this; no inferred clears. */
    if (!authored || authored->clear_flags!=2u || authored->target_display || authored->target_file ||
        authored->target_path_low || authored->target_path_high) return 0;
    CupOpeningObservedPreEffectClear3ds pass={.proof=0};
    s->busy=1;
    const int observed=observe(context,&draw.scope,&pass);
    s->busy=0;
    CupDeviceBeforeEffectCamera current;
    if (observed!=1 || pass.proof!=CUP_OPENING_CLEAR_PROOF || pass.scope.generation!=g ||
        pass.scope.epoch!=e || pass.scope.frame!=f || !same_camera_scope(&draw.scope.camera,&pass.scope.camera) ||
        !cup_original_device_boot_before_effect_camera(boot,g,e,f,&current) ||
        !same_camera_scope(&draw.scope.camera,&current) || !clear_target_current(&draw) ||
        pass.clear_flags!=authored->clear_flags || pass.target_display!=authored->target_display)
        return 0;
    for (unsigned i=0;i<4;++i) {
        /* Endpoints alone have exact linear UNORM8 conversion here. */
        const uint32_t endpoint=authored->background[i];
        if ((endpoint!=0u && endpoint!=0x3f800000u) ||
            pass.rgba8[i]!=(endpoint?255u:0u) ||
            authored->viewport[i]!=(i<2?0u:0x3f800000u) ||
            pass.viewport[i]!=authored->viewport[i]) return 0;
    }
    if (!cup_opening_c3d_clear_d24s8(pass.native_depth,pass.stencil,&draw.depth)) return 0;
    draw.color=cup_opening_c3d_clear_rgba8(pass.rgba8[0],pass.rgba8[1],pass.rgba8[2],pass.rgba8[3]);
    return cup_opening_offscreen_3ds_present_before_effect(s,boot,g,e,f,submit_observed_clear,&draw);
}
