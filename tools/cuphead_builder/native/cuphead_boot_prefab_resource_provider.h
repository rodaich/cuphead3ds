#ifndef CUPHEAD_BOOT_PREFAB_RESOURCE_PROVIDER_H
#define CUPHEAD_BOOT_PREFAB_RESOURCE_PROVIDER_H

#include "cuphead_boot_prefab_admission.h"

typedef int (*CupBootPrefabMaterialize)(uint32_t,unsigned char **,uint32_t,unsigned char **,uint32_t);
typedef int (*CupBootPrefabAwakeClone)(uint32_t,uint32_t,unsigned char *const *,uint32_t,
    unsigned char *const *,uint32_t,const uint8_t *,uint32_t,const CupBootCloneAwakeServices *,unsigned char **);

typedef struct {
    const CupBootPrefabActivation *source;
    const uint16_t *literal;
    uint32_t literal_length;
    CupBootPrefabMaterialize materialize;
    CupBootPrefabAwakeClone awake;
    int (*restore_behaviours)(uint32_t,unsigned char *const *,uint32_t);
} CupBootPrefabResourcePlan;

typedef struct {
    /* Restore all independently verified original state beyond the structural
     * plan: authored fields, external objects, cloned name/lifecycle data and
     * one original pre-Awake DontSave exclusion value per component. The
     * native wrappers are registered but not admitted to the scene. Do not
     * admit the clone or execute callbacks here. Refuse incomplete data. */
    int (*restore)(void *,uint32_t generation,uint32_t allocation_checkpoint,
        unsigned char *prototype,unsigned char *const *owners,uint32_t owner_count,
        unsigned char *const *components,uint32_t component_count,uint8_t *excluded);
    void *restore_context;
    CupBootCloneAwakeServices awake;
} CupBootPrefabResourceServices;

int cup_u_bind_boot_prefab_source_resource(uint32_t generation,
    const CupBootPrefabResourcePlan *,const CupBootPrefabResourceServices *);

/* Private generated wrapper for the original resource key, prefab and Awake. */
int cup_boot_prefab_bind_source_resource(uint32_t generation,const CupBootPrefabResourceServices *);

#endif
