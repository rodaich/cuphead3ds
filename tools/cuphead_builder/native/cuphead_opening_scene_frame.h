#ifndef CUPHEAD_OPENING_SCENE_FRAME_H
#define CUPHEAD_OPENING_SCENE_FRAME_H
#include "cuphead_boot_start_flow.h"
#include "cuphead_opening_submit_cpu.h"

typedef struct {
    uint32_t generation,epoch,frame;
    unsigned char *effect,*source,*destination;
} CupOpeningSceneTargets;

typedef struct {
    void *context;
    /* Render the actual assigned camera into the source surface and reserve
       its destination. Certify the registered original effect belongs to
       that camera, and keep both unpublished until finish commits. A refused
       compose must release its own partial state. */
    int (*compose)(void *,uint32_t,uint32_t,uint32_t,unsigned char *,CupOpeningSceneTargets *);
    int (*active)(void *,const CupOpeningSceneTargets *);
    /* A failed or invalid draw is discarded. The platform must never reuse
       the previous image as a successful original frame. */
    int (*finish)(void *,const CupOpeningSceneTargets *,int commit);
    const CupStartFxRender *unity;
    CupOpeningSubmitCpu *cpu;
    /* Stages a verified plain copy, not a substitute for failed material. */
    int (*plain)(void *,const CupOpeningSceneTargets *);
    /* Same-frame logical dimensions of the actual source, after GX unpack. */
    int (*source_extent)(void *,const CupOpeningSceneTargets *,uint32_t *,uint32_t *);
    uint8_t use_boot_settings; /* exact same original getter as the startup coroutine */
    CupOpeningRenderResources resources; /* optional independent original CheckResources owner */
    /* Optional full chain; dispatches witnessed callbacks and stages one
       terminal image, never falls back to the single-effect route. */
    int (*effects)(void *,const CupOpeningSceneTargets *);
    void *effects_context;
    /* A live camera may have BlurGamma before Grain's animation starts.
       Return success with NULL only before the original camera exists. */
    int (*camera_effect)(void *,unsigned char **);
} CupOpeningSceneFrameServices;

typedef struct CupOpeningSceneFrame {
    const struct CupOpeningSceneFrame *owner;
    CupBootStartFlow *flow;
    const CupOpeningSceneFrameServices *services;
    CupOpeningRenderDraw draw;
    CupOpeningSceneTargets targets;
    uint32_t generation,last_frame,frame_revision;
    uint8_t busy,failed;
} CupOpeningSceneFrame;

int cup_opening_scene_frame_bind(CupOpeningSceneFrame *,CupBootStartFlow *,
                                 const CupOpeningSceneFrameServices *);
int cup_opening_scene_frame_receiver(const CupOpeningSceneFrame *,unsigned char **);
/* Called only after the original flow advanced for the same live scene-0
   frame. Camera render/presentation and Unity services are real providers.
   Membership changes within an epoch invalidate the entire composition. */
int cup_opening_scene_frame_draw(void *,uint32_t generation,uint32_t epoch,
                                 uint32_t frame,uint32_t scene);
#endif
