#ifndef CUPHEAD_OPENING_EFFECT_CHAIN_H
#define CUPHEAD_OPENING_EFFECT_CHAIN_H
#include "cuphead_opening_camera_lifecycle.h"
#include "cuphead_opening_scene_frame.h"
#include "cuphead_opening_blur_render.h"

enum { CUP_OPENING_EFFECT_GRAIN=1, CUP_OPENING_EFFECT_BLUR=2 };
#define CUP_OPENING_CHAIN_TEXTURE UINT32_C(0x02ffffe7)

typedef struct {
    unsigned char *texture;
    const void *backing; /* stable identity including any native view alias */
} CupOpeningChainTarget;

typedef struct {
    uint32_t generation,epoch,frame,revision;
    uint8_t count,order[2];
    CupOpeningChainTarget source,intermediate,destination;
    uint32_t intermediate_lease;
} CupOpeningChainPlan;

typedef struct {
    const CupOpeningSceneTargets *scene;
    const CupOpeningChainPlan *plan;
    unsigned char *component;
    CupOpeningChainTarget source,destination;
    uint8_t effect,index;
} CupOpeningChainStep;

typedef struct {
    void *context;
    /* Reserve precisely the frame's observed Unity effect order and target
       views. Nothing is exposed to display here. A failed observation with a
       nonzero intermediate lease is still retired. */
    int (*plan)(void *,const CupOpeningSceneTargets *,CupOpeningChainPlan *);
    int (*active)(void *,const CupOpeningSceneTargets *,const CupOpeningChainPlan *,int intermediate_live);
    /* Out must be the immutable RGBA8 view of step.destination after the
       original callback; when effect=0 it is the verified camera copy. If
       the destination is intermediate, it is the next effect's source. */
    int (*step)(void *,const CupOpeningChainStep *,CupOpeningRasterSurface *out);
    int (*view)(void *,const CupOpeningSceneTargets *,const CupOpeningChainTarget *,
                const CupOpeningRasterSurface *);
    /* Make only the final hidden result available to the outer scanout.
       Never swap the actual display here. */
    void *stage_context; /* NULL uses context */
    int (*stage)(void *,const CupOpeningSceneTargets *,const CupOpeningRasterSurface *);
    /* Retire even if the world, effect or frame became invalid. Never publish.
       Retiring intermediate must not discard the staged final color view. */
    int (*retire)(void *,const CupOpeningSceneTargets *,uint32_t lease);
} CupOpeningChainOps;

typedef struct CupOpeningEffectChain {
    const struct CupOpeningEffectChain *owner;
    const CupOpeningCameraLifecycle *lifecycle;
    CupOpeningChainOps ops;
    uint32_t last_frame;
    uint8_t busy;
} CupOpeningEffectChain;

int cup_opening_effect_chain_bind(CupOpeningEffectChain *,const CupOpeningCameraLifecycle *,
                                  const CupOpeningChainOps *);
int cup_opening_effect_chain_draw(CupOpeningEffectChain *,const CupOpeningSceneTargets *);
/* Route a witnessed BlurGamma step through the original managed sequence
 * and the scoped two-pass CPU compositor. The caller supplies that step's
 * leased RenderTexture operations and may expose its view only on success. */
static inline int cup_opening_effect_chain_blur(const CupOpeningChainStep *step,
    CupOpeningBlurRender *render,CupOpeningBlurSubmit *submit)
{
    return step && step->scene && step->plan && step->effect==CUP_OPENING_EFFECT_BLUR && step->component &&
        step->index<step->plan->count && step->plan->order[step->index]==CUP_OPENING_EFFECT_BLUR &&
        step->plan->generation==step->scene->generation && step->plan->epoch==step->scene->epoch &&
        step->plan->frame==step->scene->frame &&
        cup_opening_blur_render_submit_original(render,step->scene->frame,step->scene->epoch,
            step->component,step->source.texture,step->destination.texture,submit);
}
#endif
