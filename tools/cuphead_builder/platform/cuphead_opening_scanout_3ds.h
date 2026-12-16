#ifndef CUPHEAD_OPENING_SCANOUT_3DS_H
#define CUPHEAD_OPENING_SCANOUT_3DS_H
#include "cuphead_opening_scene_frame.h"
#include "cuphead_opening_camera_instance.h"
#include "cuphead_opening_scanout.h"

typedef struct CupOpeningScanout3ds {
    const struct CupOpeningScanout3ds *owner;
    const CupOpeningSceneFrame *scene;
    const CupOpeningCameraInstance *camera;
    const CupBootRendererAwakeState *awake;
    const CupBootRendererSetupLayout *layout;
    uint8_t *bgr;
    CupOpeningSceneTargets staged;
    uint32_t last_frame;
    uint8_t busy;
} CupOpeningScanout3ds;

/* The owner has initialized libctru in top-screen double-buffered,
   non-wide mono BGR8 mode and holds exclusive swap control. The 288KB
   scratch must be separate from the render surfaces and framebuffers. */
int cup_opening_scanout_3ds_bind(CupOpeningScanout3ds *,const CupOpeningSceneFrame *,
    const CupOpeningCameraInstance *,const CupBootRendererAwakeState *,
    const CupBootRendererSetupLayout *,uint8_t *,size_t);
/* Use from the original CPU Blit publish callback, while the real scene0
   drawing ticket is held. Copies into private scratch; never swaps here. */
int cup_opening_scanout_3ds_stage(void *,const CupOpeningCpuTicket *,const CupOpeningRasterSurface *);
/* Plain original branch: uses the actual active scene target instead of
 * manufacturing a shader or material ticket. Still stages without swapping. */
int cup_opening_scanout_3ds_stage_plain(CupOpeningScanout3ds *,const CupOpeningSceneTargets *,
    const CupOpeningRasterSurface *);
/* Call from the scene frame's finish callback. Revalidates the exact
   camera, ticket, and display before swapping on a successful original draw. */
int cup_opening_scanout_3ds_finish(void *,const CupOpeningSceneTargets *,int);
#endif
