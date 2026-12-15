#include "cuphead_opening_offscreen_3ds.h"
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
    if (!s || s->owner!=s || s->busy) return 0;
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

int cup_opening_offscreen_3ds_readback(C3D_RenderTarget *target,u32 *linear)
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
    return R_SUCCEEDED(GSPGPU_InvalidateDataCache(linear,CUP_OPENING_RT_BYTES));
}

int cup_opening_offscreen_3ds_render(CupOpeningOffscreen3ds *s,uint32_t generation,
    uint32_t epoch,uint32_t frame,const unsigned char *effect,
    CupOpeningOffscreenDraw draw,void *context,const uint8_t **raw)
{
    CupOpeningCameraComponents cam,verified;
    if (!s || s->owner!=s || s->busy || !draw || !raw || !frame ||
        (s->generation==generation && frame<=s->last_frame) ||
        !current(s,generation,epoch,effect,&cam)) return 0;
    s->busy=1;
    int ok=0;
    if (!C3D_FrameBegin(0)) goto end;
    s->generation=generation;
    s->last_frame=frame;
    int drew=C3D_FrameDrawOn(s->target) && draw(context,&cam);
    C3D_FrameEnd(0);
    if (!drew || !current(s,generation,epoch,effect,&verified) ||
        !cup_opening_offscreen_3ds_readback(s->target,s->linear) ||
        !current(s,generation,epoch,effect,&verified)) goto end;
    *raw=(const uint8_t *)s->linear;
    ok=1;
end:
    s->busy=0;
    return ok;
}
