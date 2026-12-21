#ifndef CUPHEAD_OPENING_RT_STATE_3DS_H
#define CUPHEAD_OPENING_RT_STATE_3DS_H
#include "cuphead_opening_effect_targets_3ds.h"

struct CupOpeningRtBank3ds;
typedef struct CupOpeningRt3ds {
    const struct CupOpeningRt3ds *owner;
    struct CupOpeningRtBank3ds *bank;
    unsigned char *wrapper;
    CupOpeningRasterSurface rows;
    uint32_t generation,format,proof;
    uint8_t filter,wrap_u,wrap_v;
} CupOpeningRt3ds;

typedef struct CupOpeningRtBank3ds {
    const struct CupOpeningRtBank3ds *owner;
    CupOpeningTargets3ds *registry;
    CupOpeningRt3ds *source,*intermediate,*terminal;
    uint32_t generation;
} CupOpeningRtBank3ds;

/* One ABI-opaque managed RenderTexture backed by caller-owned CPU rows.
 * Initial properties must be attested by the real renderer at creation.
 * No flags or sampler defaults are inferred from RGBA layout. */
int cup_opening_rt_3ds_open(CupOpeningRt3ds *,const CupOpeningRasterSurface *,
    uint32_t format,uint32_t proof,uint8_t filter,uint8_t wrap_u,uint8_t wrap_v);
int cup_opening_rt_3ds_close(CupOpeningRt3ds *);

/* The first wrapper backs the mounted camera's source rows. The second
 * has independent inter-effect storage, not the terminal color or Blur
 * temporary. The terminal wrapper backs the actual mounted destination.
 * The provider must own the live camera binding. Bind before any draw. Stop borrowers before unbinding. */
int cup_opening_rt_bank_3ds_bind_mounted(CupOpeningRtBank3ds *,CupOpeningTargets3ds *,
    CupOpeningRt3ds *source,CupOpeningRt3ds *intermediate,CupOpeningRt3ds *terminal);
/* Resolve only inside the registry's admitted original camera frame. */
int cup_opening_rt_bank_3ds_resolve(void *,const CupOpeningCameraComponents *,uint32_t,uint32_t,uint32_t,
    unsigned char **,unsigned char **,const CupOpeningRasterSurface **);
int cup_opening_rt_bank_3ds_unbind(CupOpeningRtBank3ds *);
/* Renderer callbacks (or forward from an enclosing provider context).
 * Only the exact live scene-frame lease may access these properties. */
int cup_opening_rt_bank_3ds_describe(void *,const CupOpeningSceneTargets *,
    const CupOpeningChainTarget *,CupOpeningRtState3ds *);
int cup_opening_rt_bank_3ds_set_filter(void *,const CupOpeningSceneTargets *,
    const CupOpeningRtState3ds *,uint32_t);
#endif
