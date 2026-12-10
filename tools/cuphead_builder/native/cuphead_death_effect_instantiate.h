#ifndef CUPHEAD_DEATH_EFFECT_INSTANTIATE_H
#define CUPHEAD_DEATH_EFFECT_INSTANTIATE_H
#include <stdint.h>
#define CUP_DEATH_EFFECT_COMPONENT UINT32_C(0x02000a09)
enum {
    CUP_DEATH_CLONE_GRAPH=1u, CUP_DEATH_CLONE_SERIALIZED=2u, CUP_DEATH_CLONE_SCENE=4u,
    CUP_DEATH_CLONE_LIFECYCLE=8u, CUP_DEATH_CLONE_COMPLETE=15u
};
typedef struct { unsigned char *component; uint32_t generation,completed; } CupDeathEffectClone;
/* The trusted original prefab service must clone the full original source as
 * an independent scene root, restore its actual authored state and execute
 * applicable lifecycle before reporting success. This scope ends before the
 * recompiled Create handles name cleanup and Init; neither is injected here. */
typedef int (*CupDeathEffectCloneService)(void *,const unsigned char *,uint32_t,CupDeathEffectClone *);

int cup_u_bind_death_effect_clone(uint32_t generation,CupDeathEffectCloneService,void *);
int cup_u_enroll_death_effect_prototype(uint32_t generation,const unsigned char *prototype);
int cup_u_instantiate_death_effect(const unsigned char *prototype,unsigned char **clone);
#endif
