#ifndef CUPHEAD_OPENING_TARGETS_3DS_H
#define CUPHEAD_OPENING_TARGETS_3DS_H
#include "cuphead_opening_camera_pass_3ds.h"
#include "cuphead_opening_scanout_3ds.h"
#include "cuphead_opening_target_lease.h"
#include "cuphead_original_device_boot.h"
#include "cuphead_opening_surfaces_3ds.h"

typedef struct CupOpeningTargets3ds {
    const struct CupOpeningTargets3ds *owner;
    const CupOriginalDeviceBoot *boot;
    const CupOpeningOffscreen3ds *offscreen;
    const CupOpeningScanout3ds *scanout;
    CupOpeningTargetLease *lease;
    CupOpeningSurfaces3ds *surfaces;
    const void *source_rows;
    CupOpeningCameraComponents camera;
    CupOpeningTargetPair pair;
    const C3D_RenderTarget *target;
    const void *depth,*linear;
    const CupOpeningRasterSurface *destination;
    uint32_t generation,epoch,registered_frame,scene_revision;
    CupOpeningResolveTargets resolve;
    void *resolve_context;
    /* Private compositor owns immutable scratch ranges while mounted.
     * Runtime destination resolution may not target either range. */
    const CupOpeningFxViews *fx_views;
    const void *fx_encoded,*fx_rgba;
    size_t fx_encoded_bytes,fx_rgba_bytes;
    uint8_t resolving;
} CupOpeningTargets3ds;

/* Bind once before starting scene 0. The lease cannot be used until the
 * actual camera and stock render-target mapping are registered. */
int cup_opening_targets_3ds_bind(CupOpeningTargets3ds *,const CupOriginalDeviceBoot *,
    const CupOpeningOffscreen3ds *,const CupOpeningScanout3ds *,CupOpeningTargetLease *);
/* Private mounted route: pin the exclusive source rows and hold the
 * surfaces until the exact registry and lease can be disconnected. */
int cup_opening_targets_3ds_mount(CupOpeningTargets3ds *,const CupOriginalDeviceBoot *,
    CupOpeningSurfaces3ds *,CupOpeningTargetLease *);
/* Stop compositor consumers first. Cannot disconnect during a held ticket,
 * resolver callback, or running scene frame. No target copy/rebind. */
int cup_opening_targets_3ds_unmount(CupOpeningTargets3ds *);
/* Low-level explicit registration for non-private adapters/tests.
 * Private composition installs its own resolver and refuses this entry.
 * It supplies the existing managed RenderTexture wrappers and stable native
 * destination, not a guessed pair. The registry does not create wrappers or
 * prove the stock Unity view/sampler properties. Publish once for each exact
 * opening frame before its offscreen draw, and never change a held lease.
 * The admitted membership revision must still match at publication. */
int cup_opening_targets_3ds_register(CupOpeningTargets3ds *,uint32_t epoch,uint32_t frame,
    unsigned char *source,unsigned char *destination,const CupOpeningRasterSurface *);
/* Private camera compose callback: authenticate, publish and reserve inside
 * the exact frame, with no intervening renderer dispatch. */
int cup_opening_targets_3ds_reserve(void *,const CupOpeningCameraComponents *,uint32_t,uint32_t,uint32_t,
    unsigned char **,unsigned char **);
int cup_opening_targets_3ds_read(void *,const CupOpeningCameraComponents *,uint32_t,uint32_t,uint32_t,
    CupOpeningTargetPair *);
/* Borrow the exact registered destination descriptor for the active plain
 * branch. No material, alpha, or sampler proof is inferred by this read. */
int cup_opening_targets_3ds_plain_destination(void *,const CupOpeningSceneTargets *,CupOpeningRasterSurface *);
/* CPU restricted effect destination, before raster and before publish. */
int cup_opening_targets_3ds_output(void *,const CupOpeningCpuTicket *,const CupOpeningRasterSurface *);
#endif
