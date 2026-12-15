#ifndef CUPHEAD_OPENING_CAMERA_FOREST_H
#define CUPHEAD_OPENING_CAMERA_FOREST_H
#include "cuphead_unity_scene_view_state.h"
#include "cuphead_opening_grain_source.h"

typedef struct {
    uint32_t owner,transform;
} CupOpeningCameraAncestor;
typedef struct {
    uint32_t owner_count,component_count,renderer_camera,camera,effect,ancestor_count;
    const CupOpeningCameraAncestor *ancestors;
    CupCameraAuthoredState state;
} CupOpeningCameraForestPlan;
typedef struct {
    unsigned char *renderer_camera,*camera,*effect;
} CupOpeningCameraComponents;
extern const CupOpeningCameraForestPlan cup_original_opening_camera_forest;

/* Hydrate the exact Camera in a fresh authored clone before publishing it or
 * parenting its root under the renderer. No Camera search or fallback. */
int cup_opening_camera_forest_hydrate(const CupOpeningCameraForestPlan *,uint32_t,
    unsigned char *const *,uint32_t,unsigned char *const *,uint32_t,CupOpeningCameraComponents *);
/* The private builder emits this structural constructor. Registered wrappers
 * are not scene-admitted or Awake yet. A partial failure requires discarding
 * the staging arena; no incomplete clone may enter the original lifecycle. */
int cup_original_opening_camera_materialize(uint32_t,unsigned char **,uint32_t,
    unsigned char **,uint32_t,CupOpeningCameraComponents *);
/* Private clone compiled with its original grain section. Resolve the real
 * Shader before releasing the clone to admission and lifecycle services. */
int cup_original_opening_camera_prepare(uint32_t,unsigned char **,uint32_t,
    unsigned char **,uint32_t,CupOpeningCameraComponents *,CupOpeningShaderResolve,void *);
#endif
