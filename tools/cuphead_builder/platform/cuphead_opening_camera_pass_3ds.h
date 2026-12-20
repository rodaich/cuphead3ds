#ifndef CUPHEAD_OPENING_CAMERA_PASS_3DS_H
#define CUPHEAD_OPENING_CAMERA_PASS_3DS_H
#include "cuphead_opening_offscreen_3ds.h"
#include "cuphead_opening_scanout_3ds.h"
#include "cuphead_opening_fx_views.h"

/* CPU subset of the original source binding at this draw: one linear
 * color view with the verified GX readback row order. Renderer attestation
 * is mandatory; this adapter does not infer filter or orientation. */
enum { CUP_OPENING_CAMERA_LINEAR_RGBA8_2D=1,CUP_OPENING_CAMERA_NATIVE_ROWS=2,
       CUP_OPENING_CAMERA_ORDINARY_FILTER=4,CUP_OPENING_CAMERA_VIEW_PROOF=7 };
typedef struct {
    const CupOpeningSampleRoute *route;
    const unsigned char *texture;
    uint32_t width,height,first,count,proof;
    uint8_t wrap_u,wrap_v,min_filter,mag_filter,mip_filter;
} CupOpeningCameraSourceBinding;

typedef int (*CupOpeningDescribeCameraSource)(void *,const CupOpeningCpuTicket *,
    const CupOpeningSampleRoute *,const unsigned char *,CupOpeningCameraSourceBinding *);
/* Read-only authority for the live, original plain Blit raster state. */
typedef int (*CupOpeningAttestPlain)(void *,const CupOpeningSceneTargets *,uint32_t *proof);
enum { CUP_OPENING_TARGET_EXTERNAL=1, CUP_OPENING_TARGET_SURFACE_OWNED=2 };
/* The renderer's live camera owner returns its existing wrapper pair plus
 * borrowed destination storage. Resolution may not publish or run another
 * frame. Return EXTERNAL with explicit destination storage, or SURFACE_OWNED
 * with a null destination descriptor to bind the exact pair to mounted
 * compositor storage. Neither mode creates managed wrappers. The registry
 * checks lifetime and publishes before taking the lease. */
typedef int (*CupOpeningResolveTargets)(void *,const CupOpeningCameraComponents *,uint32_t,uint32_t,uint32_t,
    unsigned char **,unsigned char **,const CupOpeningRasterSurface **);
struct CupOpeningDraw3ds;
struct CupOpeningTargetLease;
struct CupOpeningTargets3ds;
struct CupOpeningSurfaces3ds;

typedef struct {
    void *context;
    /* Reserve the real Unity render-target object pair for this camera.
     * On refusal, nothing remains reserved. The owner verifies stock tilted
     * projection and linear RGBA8; this adapter cannot infer these. */
    int (*reserve)(void *,const CupOpeningCameraComponents *,uint32_t,uint32_t,uint32_t,
                   unsigned char **source,unsigned char **destination);
    int (*matches)(void *,const CupOpeningCameraComponents *,const CupOpeningSceneTargets *);
    void (*release)(void *,const CupOpeningSceneTargets *);
    CupOpeningOffscreenDraw draw;
    /* Independent typed lease context. NULL keeps legacy single-owner callbacks. */
    void *target_context;
    /* When supplied, bind owns both source and destination of the exact
     * active CPU draw. Existing source or publish hooks are refused. */
    CupOpeningDescribeCameraSource describe_source;
    void *source_context; /* NULL retains the legacy draw context */
    /* Retire this draw's GPU borrowers after the offscreen call returns,
       including on failed draws. This is not permission to publish an image. */
    int (*settle)(void *,uint32_t generation,uint32_t frame);
} CupOpeningCameraPassOps;

typedef struct CupOpeningCameraPass3ds {
    const struct CupOpeningCameraPass3ds *owner;
    CupOpeningOffscreen3ds *offscreen;
    CupOpeningScanout3ds *scanout;
    CupOpeningCameraPassOps ops;
    CupOpeningSubmitCpu *cpu;
    CupOpeningAttestPlain attest_plain;
    CupOpeningSceneTargets targets;
    CupOpeningRasterSurface source;
    CupOpeningMip source_mip;
    uint32_t last_frame;
    uint8_t busy;
} CupOpeningCameraPass3ds;

/* Configure services before attaching them to the scene. Source scratch
 * and scanout scratch must remain exclusive; cpu retains its own context. */
int cup_opening_camera_pass_3ds_bind(CupOpeningCameraPass3ds *,CupOpeningOffscreen3ds *,
    CupOpeningScanout3ds *,const CupOpeningCameraPassOps *,uint8_t *,size_t,
    const CupStartFxRender *,CupOpeningSubmitCpu *,CupOpeningSceneFrameServices *);
/* Original-only composition. Requires private generated mip proof, dedicated
 * camera/source and scanout/publish hooks, and a mounted SDK surface lease.
 * Rejects any alias between GPU/readback storage and compositor scratch. Neither
 * provider callbacks nor hardware are invoked during this transaction.
 * On refusal the prior CPU, camera, material and service configs survive. */
int cup_original_opening_camera_pass_3ds_bind(CupOpeningCameraPass3ds *,
    CupOpeningScanout3ds *,struct CupOpeningDraw3ds *,struct CupOpeningTargetLease *,
    CupOpeningDescribeCameraSource,CupOpeningAttestPlain,CupOpeningResolveTargets,void *,uint8_t *,size_t,
    const CupStartFxRender *,CupOpeningSubmitCpu *,CupOpeningFxViews *,
    CupOpeningSceneFrameServices *);
/* Startup provider entry: reserve the real surface owner and publish the
 * frame services together. On rejected composition the lease is rolled back.
 * Stop the consumers and unmount the registry before closing these surfaces. */
int cup_original_opening_camera_pass_3ds_mount(CupOpeningCameraPass3ds *,
    struct CupOpeningDraw3ds *,struct CupOpeningSurfaces3ds *,struct CupOpeningTargets3ds *,
    struct CupOpeningTargetLease *,CupOpeningDescribeCameraSource,CupOpeningAttestPlain,
    CupOpeningResolveTargets,void *,const CupStartFxRender *,CupOpeningSubmitCpu *,
    CupOpeningFxViews *,CupOpeningSceneFrameServices *);
int cup_opening_camera_pass_3ds_current(void *,const CupOpeningSceneTargets *);
/* Same-ticket camera source for the source texture route, only. The caller
 * still verifies sampler flags, original view route and sampling orientation. */
int cup_opening_camera_pass_3ds_source(CupOpeningCameraPass3ds *,const CupOpeningCpuTicket *,
    const unsigned char *texture,CupOpeningMip *);
/* Shared source descriptor validation. Caller must check the exact active
 * ticket and immutable row ownership before and after this callback. */
int cup_opening_camera_pass_3ds_describe_rows(CupOpeningCameraPass3ds *,const CupOpeningCpuTicket *,
    const CupOpeningSampleRoute *,const unsigned char *,const CupOpeningMip *,CupOpeningSampler *);
/* For the CPU effect publisher; staging here doesn't swap the screen. */
int cup_opening_camera_pass_3ds_publish(void *,const CupOpeningCpuTicket *,
    const CupOpeningRasterSurface *);
#endif
