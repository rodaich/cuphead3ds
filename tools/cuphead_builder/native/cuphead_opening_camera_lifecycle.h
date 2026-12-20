#ifndef CUPHEAD_OPENING_CAMERA_LIFECYCLE_H
#define CUPHEAD_OPENING_CAMERA_LIFECYCLE_H
#include "cuphead_opening_camera_material.h"

enum { CUP_OPENING_CAMERA_AWAKE=1, CUP_OPENING_CAMERA_FX_ON_ENABLE=2, CUP_OPENING_CAMERA_BLUR_ON_ENABLE=4 };
typedef struct {
    uint32_t generation,epoch,revision;
    uint8_t events[3], count;
} CupOpeningCameraActivation;
typedef int (*CupOpeningCameraActivationOrder)(void *,const CupOpeningCameraComponents *,
    unsigned char *const *,uint32_t,unsigned char *const *,uint32_t,CupOpeningCameraActivation *);

typedef struct {
    const void *owner;
    const CupOpeningCameraInstance *instance;
    CupOpeningFxMaterialOwner *material,*blur_material;
    CupOpeningCameraActivationOrder order;
    void *order_context;
    unsigned char *effect,*blur;
    uint32_t generation,epoch,start_frame,blur_start_frame;
    uint8_t dispatching,activated,failed;
} CupOpeningCameraLifecycle;

/* Service used by the private camera binding. The observation owner
 * authenticates cross-object callback order; this adapter never invents it. */
int cup_opening_camera_lifecycle_bind(CupOpeningCameraLifecycle *,const CupOpeningCameraInstance *,
    CupOpeningFxMaterialOwner *,CupOpeningCameraActivationOrder,void *);
int cup_opening_camera_lifecycle_activate(void *,uint32_t,const CupOpeningCameraComponents *,
    unsigned char *const *,uint32_t,unsigned char *const *,uint32_t);
/* Dispatch an already scheduled original Start event. The caller must be the
 * engine's pre-update scheduler, not Setup or a draw callback. BlurGamma
 * Start is a separate original CheckResources override, not this entry.
 * Disabled
 * objects don't consume Start. Refusal after invocation is terminal. */
int cup_opening_camera_lifecycle_start(CupOpeningCameraLifecycle *,const CupBootRendererAwakeState *,
    const CupBootRendererSetupLayout *,uint32_t generation,uint32_t epoch,uint32_t frame,unsigned char *);
int cup_opening_camera_lifecycle_blur_start(CupOpeningCameraLifecycle *,const CupBootRendererAwakeState *,
    const CupBootRendererSetupLayout *,uint32_t generation,uint32_t epoch,uint32_t frame,unsigned char *);
int cup_opening_camera_lifecycle_bind_effects(CupOpeningCameraLifecycle *,const CupOpeningCameraInstance *,
    CupOpeningFxMaterialOwner *,CupOpeningFxMaterialOwner *,CupOpeningCameraActivationOrder,void *);
int cup_opening_camera_lifecycle_shader(void *,uint32_t,const uint8_t *,unsigned char **);

/* Mount into the exact generated clone and renderer material owner. No
 * scene is opened by this binding. The provider still supplies order. */
static inline int cup_original_opening_camera_bind_lifecycle(CupOpeningCameraLifecycle *s,
    CupOpeningCameraInstance *instance,CupOpeningCameraInstanceServices *storage,
    unsigned char *prefab,const uint8_t *excluded,uint32_t exclusion_count,
    unsigned char **owners,uint32_t owner_count,unsigned char **components,uint32_t component_count,
    CupOpeningFxMaterialOwner *material,CupOpeningCameraActivationOrder order,void *context)
{
    if (!cup_opening_camera_lifecycle_bind(s,instance,material,order,context)) return 0;
    if (cup_original_opening_camera_bind_material(instance,storage,prefab,excluded,exclusion_count,
        owners,owner_count,components,component_count,material,cup_opening_camera_lifecycle_activate,s))
        return 1;
    *s=(CupOpeningCameraLifecycle){0};
    return 0;
}

static inline int cup_original_opening_camera_bind_effect_lifecycle(CupOpeningCameraLifecycle *s,
    CupOpeningCameraInstance *instance,CupOpeningCameraInstanceServices *storage,
    unsigned char *prefab,const uint8_t *excluded,uint32_t exclusion_count,
    unsigned char **owners,uint32_t owner_count,unsigned char **components,uint32_t component_count,
    CupOpeningFxMaterialOwner *grain,CupOpeningFxMaterialOwner *blur,
    CupOpeningCameraActivationOrder order,void *context)
{
    if (!grain || grain->identity!=&cup_original_opening_shader_identity || !blur ||
        blur->blur_identity!=&cup_original_opening_blur_shader_identity ||
        !cup_opening_camera_lifecycle_bind_effects(s,instance,grain,blur,order,context)) return 0;
    if (cup_original_opening_camera_bind_instance_split(instance,storage,prefab,excluded,exclusion_count,
        owners,owner_count,components,component_count,cup_opening_camera_lifecycle_shader,s,
        cup_opening_camera_lifecycle_activate,s)) return 1;
    *s=(CupOpeningCameraLifecycle){0};
    return 0;
}
#endif
