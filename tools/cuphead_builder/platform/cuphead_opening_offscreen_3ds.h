#ifndef CUPHEAD_OPENING_OFFSCREEN_3DS_H
#define CUPHEAD_OPENING_OFFSCREEN_3DS_H
#include <3ds/types.h>
#include <3ds/gfx.h>
#include <3ds/gpu/enums.h>
#include <3ds/gpu/gx.h>
#include <c3d/renderqueue.h>
#include "cuphead_opening_camera_instance.h"
#include "cuphead_original_device_boot.h"

enum { CUP_OPENING_RT_WIDTH=240, CUP_OPENING_RT_HEIGHT=400,
       CUP_OPENING_RT_BYTES=CUP_OPENING_RT_WIDTH*CUP_OPENING_RT_HEIGHT*4 };
typedef struct {
    C3D_RenderTarget *target;
    u32 *linear;
    const void *color,*depth;
} CupOpeningOffscreenBuffers3ds;

typedef struct CupOpeningOffscreen3ds {
    const struct CupOpeningOffscreen3ds *owner;
    const CupOpeningCameraInstance *camera;
    const CupBootRendererAwakeState *awake;
    const CupBootRendererSetupLayout *layout;
    C3D_RenderTarget *target;
    u32 *linear;
    /* Exact attachments borrowed by the queued frame. Never discharge a
       pending frame by waiting on a replacement target or linear buffer. */
    CupOpeningOffscreenBuffers3ds borrowed;
    uint32_t generation,last_frame,pending_frame,completed_frame;
    uint8_t busy;
} CupOpeningOffscreen3ds;

/* Called by the exclusive Citro3D owner on its render thread, after C3D_Init
 * and outside any frame. Storage must initially be zero. The offscreen target
 * is never attached to an LCD. Close before C3D_Fini. */
int cup_opening_offscreen_3ds_open(CupOpeningOffscreen3ds *,
    const CupOpeningCameraInstance *,const CupBootRendererAwakeState *,
    const CupBootRendererSetupLayout *);
int cup_opening_offscreen_3ds_close(CupOpeningOffscreen3ds *);

/* Low-level transfer, also used by the separate SDK calibration fixture.
 * Call only after FrameEnd on the owning thread, with a full-sized,
 * 128-byte-aligned linear allocation disjoint from the render target. */
int cup_opening_offscreen_3ds_readback(C3D_RenderTarget *,u32 *linear);

/* Page-archive device_done hook for this offscreen queue only. The cache
 * owner calls ack outside the draw, before starting the next frame. A
 * completion may retire textures even when the image is rejected. It
 * does not attest any other GPU submission or permit a scanout. */
/* Retry only the transfer fence of a rejected draw. Never makes pixels
 * presentable or advances the camera/scene. Call before releasing borrowers. */
int cup_opening_offscreen_3ds_drain(CupOpeningOffscreen3ds *);
bool cup_opening_offscreen_3ds_device_done(void *,uint32_t generation,uint64_t frame);

/* Render the actual authored camera, including its clear state. The callback
 * may emit draw commands but must not begin/end frames or change the target.
 * Raw readback is GX linear RGBA8 in rotated target coordinates, NOT a CPU
 * RasterSurface. The owner must calibrate/map its order before sampling it.
 * The borrowed range is valid until the next render or close. */
typedef int (*CupOpeningOffscreenDraw)(void *,const CupOpeningCameraComponents *);
int cup_opening_offscreen_3ds_render(CupOpeningOffscreen3ds *,uint32_t generation,
    uint32_t epoch,uint32_t frame,const unsigned char *effect,
    CupOpeningOffscreenDraw,void *,const uint8_t **raw);
/* Before effect activation the camera is the authored scene camera, not the
 * renderer clone. Call only inside the admitted draw_before_effect hook.
 * The provider must use observed original viewport/clear/depth/draw state;
 * no synthesized clear or fallback draw is provided. Render only, no swap.
 * This uses the same transfer/retirement queue as the effect-camera path. */
typedef int (*CupOpeningBeforeEffectDraw)(void *,const CupDeviceBeforeEffectCamera *);
int cup_opening_offscreen_3ds_render_before_effect(CupOpeningOffscreen3ds *,
    const CupOriginalDeviceBoot *,uint32_t generation,uint32_t epoch,uint32_t frame,
    CupOpeningBeforeEffectDraw,void *,const uint8_t **raw);
/* As above, with the calibrated top-screen quarter-turn viewport and
 * exclusive double-buffered mono BGR8 ownership. Call inside the same
 * pre-effect hook. Only a completed, still-current pass may swap. */
int cup_opening_offscreen_3ds_present_before_effect(CupOpeningOffscreen3ds *,
    const CupOriginalDeviceBoot *,uint32_t generation,uint32_t epoch,uint32_t frame,
    CupOpeningBeforeEffectDraw,void *);
typedef int (*CupOpeningBeforeEffectSettle)(void *,uint32_t generation,uint32_t frame);
/* The live renderer must acknowledge its borrowers after exact-frame
 * readback, before any framebuffer is presented. On refusal leave scanout
 * untouched; the owner retains and drains its pending draw at shutdown. */
int cup_opening_offscreen_3ds_present_before_effect_fenced(CupOpeningOffscreen3ds *,
    const CupOriginalDeviceBoot *,uint32_t generation,uint32_t epoch,uint32_t frame,
    CupOpeningBeforeEffectDraw,CupOpeningBeforeEffectSettle,void *);
enum {
    CUP_OPENING_CLEAR_FULL_TARGET=1u,
    CUP_OPENING_CLEAR_NO_GEOMETRY=2u,
    CUP_OPENING_CLEAR_NO_GUI_OR_FLARES=4u,
    CUP_OPENING_CLEAR_NO_INJECTED_COMMANDS=8u,
    CUP_OPENING_CLEAR_LINEAR_DEPTH_STENCIL=16u,
    CUP_OPENING_CLEAR_PROOF=31u
};
typedef struct {
    CupDeviceBeforeEffectCamera camera;
    uint32_t generation,epoch,frame;
} CupOpeningPreEffectScope3ds;
typedef struct {
    CupOpeningPreEffectScope3ds scope;
    uint32_t proof;
    uint32_t viewport[4]; /* live normalized binary32 bounds, not source defaults */
    uint32_t clear_flags,target_display;
    uint8_t rgba8[4],stencil;
    uint32_t native_depth; /* independently established GPU endpoint */
} CupOpeningObservedPreEffectClear3ds;
/* Read-only authority for the complete live camera pass. The proof is not
 * implied by a serialized forest or by unsupported work being omitted. */
typedef int (*CupOpeningObservePreEffectClear3ds)(void *,const CupOpeningPreEffectScope3ds *,
    CupOpeningObservedPreEffectClear3ds *);
/* Submit a genuinely observed clear-only pass, no fallback. Reject it
 * before touching the GPU if live commands, viewport or clear cannot be
 * accounted for. Offscreen submission/fence/scanout retain existing gates. */
int cup_opening_offscreen_3ds_present_observed_clear(CupOpeningOffscreen3ds *,
    const CupOriginalDeviceBoot *,uint32_t generation,uint32_t epoch,uint32_t frame,
    CupOpeningObservePreEffectClear3ds,void *);
#endif
