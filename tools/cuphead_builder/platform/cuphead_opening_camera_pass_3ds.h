#ifndef CUPHEAD_OPENING_CAMERA_PASS_3DS_H
#define CUPHEAD_OPENING_CAMERA_PASS_3DS_H
#include "cuphead_opening_offscreen_3ds.h"
#include "cuphead_opening_scanout_3ds.h"

typedef struct {
    void *context;
    /* Reserve the real Unity render-target object pair for this camera.
     * On refusal, nothing remains reserved. The owner verifies stock tilted
     * projection and linear RGBA8; this adapter cannot infer these. */
    int (*reserve)(void *,const CupOpeningCameraComponents *,uint32_t,uint32_t,uint32_t,
                   unsigned char **source,unsigned char **destination);
    int (*matches)(void *,const CupOpeningCameraComponents *,const CupOpeningSceneTargets *);
    void (*release)(void *,const CupOpeningSceneTargets *);
    CupOpeningOffscreenDraw draw;
    /* Independent typed lease context. NULL keeps legacy single-owner callbacks. */
    void *target_context;
} CupOpeningCameraPassOps;

typedef struct CupOpeningCameraPass3ds {
    const struct CupOpeningCameraPass3ds *owner;
    CupOpeningOffscreen3ds *offscreen;
    CupOpeningScanout3ds *scanout;
    CupOpeningCameraPassOps ops;
    CupOpeningSceneTargets targets;
    CupOpeningRasterSurface source;
    uint32_t last_frame;
    uint8_t busy;
} CupOpeningCameraPass3ds;

/* Configure services before attaching them to the scene. Source scratch
 * and scanout scratch must remain exclusive; cpu retains its own context. */
int cup_opening_camera_pass_3ds_bind(CupOpeningCameraPass3ds *,CupOpeningOffscreen3ds *,
    CupOpeningScanout3ds *,const CupOpeningCameraPassOps *,uint8_t *,size_t,
    const CupStartFxRender *,CupOpeningSubmitCpu *,CupOpeningSceneFrameServices *);
/* Same-ticket camera source for the source texture route, only. The caller
 * still verifies sampler flags, original view route and sampling orientation. */
int cup_opening_camera_pass_3ds_source(CupOpeningCameraPass3ds *,const CupOpeningCpuTicket *,
    const unsigned char *texture,CupOpeningMip *);
/* For the CPU effect publisher; staging here doesn't swap the screen. */
int cup_opening_camera_pass_3ds_publish(void *,const CupOpeningCpuTicket *,
    const CupOpeningRasterSurface *);
#endif
