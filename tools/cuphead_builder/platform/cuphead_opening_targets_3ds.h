#ifndef CUPHEAD_OPENING_TARGETS_3DS_H
#define CUPHEAD_OPENING_TARGETS_3DS_H
#include "cuphead_opening_offscreen_3ds.h"
#include "cuphead_opening_scanout_3ds.h"
#include "cuphead_opening_target_lease.h"
#include "cuphead_original_device_boot.h"

typedef struct CupOpeningTargets3ds {
    const struct CupOpeningTargets3ds *owner;
    const CupOriginalDeviceBoot *boot;
    const CupOpeningOffscreen3ds *offscreen;
    const CupOpeningScanout3ds *scanout;
    CupOpeningTargetLease *lease;
    CupOpeningCameraComponents camera;
    CupOpeningTargetPair pair;
    const C3D_RenderTarget *target;
    const void *depth,*linear;
    const CupOpeningRasterSurface *destination;
    uint32_t generation,epoch,registered_frame;
} CupOpeningTargets3ds;

/* Bind once before starting scene 0. The lease cannot be used until the
 * actual camera and stock render-target mapping are registered. */
int cup_opening_targets_3ds_bind(CupOpeningTargets3ds *,const CupOriginalDeviceBoot *,
    const CupOpeningOffscreen3ds *,const CupOpeningScanout3ds *,CupOpeningTargetLease *);
/* Called by the original renderer owner once the authored camera exists.
 * It supplies the existing managed RenderTexture wrappers and stable native
 * destination, not a guessed pair. The registry does not create wrappers or
 * prove the stock Unity view/sampler properties. Publish once for each exact
 * opening frame before its offscreen draw, and never change a held lease. */
int cup_opening_targets_3ds_register(CupOpeningTargets3ds *,uint32_t epoch,uint32_t frame,
    unsigned char *source,unsigned char *destination,const CupOpeningRasterSurface *);
int cup_opening_targets_3ds_read(void *,const CupOpeningCameraComponents *,uint32_t,uint32_t,uint32_t,
    CupOpeningTargetPair *);
/* Borrow the exact registered destination descriptor for the active plain
 * branch. No material, alpha, or sampler proof is inferred by this read. */
int cup_opening_targets_3ds_plain_destination(void *,const CupOpeningSceneTargets *,CupOpeningRasterSurface *);
/* CPU restricted effect destination, before raster and before publish. */
int cup_opening_targets_3ds_output(void *,const CupOpeningCpuTicket *,const CupOpeningRasterSurface *);
#endif
