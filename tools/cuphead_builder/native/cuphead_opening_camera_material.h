#ifndef CUPHEAD_OPENING_CAMERA_MATERIAL_H
#define CUPHEAD_OPENING_CAMERA_MATERIAL_H
#include "cuphead_opening_camera_instance.h"
#include "cuphead_opening_fx_material_owner.h"
#include "cuphead_object_arena.h"

/* The private built camera clone consumes the same Shader handle that
 * Start and per-frame CheckResources use. Awake/OnEnable dispatch remains
 * the scene lifecycle owner's responsibility with its own context. */
static inline int cup_original_opening_camera_bind_material(CupOpeningCameraInstance *instance,
    CupOpeningCameraInstanceServices *storage,unsigned char *prefab,
    const uint8_t *excluded,uint32_t exclusion_count,unsigned char **owners,uint32_t owner_count,
    unsigned char **components,uint32_t component_count,CupOpeningFxMaterialOwner *material,
    CupOpeningCameraActivate activate,void *context)
{
    return material && material->owner==material && material->generation==cup_rt_generation() &&
        material->identity==&cup_original_opening_shader_identity && !material->busy &&
        cup_original_opening_camera_bind_instance_split(instance,storage,prefab,excluded,exclusion_count,
            owners,owner_count,components,component_count,cup_opening_fx_material_owner_shader,material,
            activate,context);
}
#endif
