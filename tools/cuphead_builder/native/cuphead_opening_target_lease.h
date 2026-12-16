#ifndef CUPHEAD_OPENING_TARGET_LEASE_H
#define CUPHEAD_OPENING_TARGET_LEASE_H
#include "cuphead_opening_camera_forest.h"
#include "cuphead_opening_scene_frame.h"

/* Private native wrapper tag; not a Unity metadata token. A native provider
 * also has to confirm the backing storage, not merely the arena type. */
#define CUP_U_OPENING_RENDER_TEXTURE UINT32_C(0x02ffffe7)

typedef struct {
    unsigned char *source,*destination;
    /* Backing resource identities, not necessarily CPU addresses. */
    const void *source_view,*destination_view;
    uint32_t revision;
} CupOpeningTargetPair;
typedef int (*CupOpeningTargetRead)(void *,const CupOpeningCameraComponents *,
    uint32_t generation,uint32_t epoch,uint32_t frame,CupOpeningTargetPair *);

typedef struct CupOpeningTargetLease {
    const struct CupOpeningTargetLease *owner;
    CupOpeningTargetRead read;
    void *context;
    CupOpeningSceneTargets held;
    CupOpeningCameraComponents camera;
    CupOpeningTargetPair pair;
    uint32_t generation,latest_frame;
    uint8_t busy;
} CupOpeningTargetLease;

/* The owner may serve only registered original targets for this exact camera
 * and frame: live 400x240 logical, linear RGBA8, no MSAA or mip reinterpretation.
 * A read is side-effect free and must return new revision on backing changes.
 * One render thread owns the provider and lease; no asynchronous retention. */
int cup_opening_target_lease_bind(CupOpeningTargetLease *,CupOpeningTargetRead,void *);
int cup_opening_target_lease_reserve(void *,const CupOpeningCameraComponents *,uint32_t,uint32_t,uint32_t,
    unsigned char **,unsigned char **);
int cup_opening_target_lease_matches(void *,const CupOpeningCameraComponents *,const CupOpeningSceneTargets *);
void cup_opening_target_lease_release(void *,const CupOpeningSceneTargets *);
#endif
