#ifndef CUPHEAD_OPENING_STARTUP_MOUNT_3DS_H
#define CUPHEAD_OPENING_STARTUP_MOUNT_3DS_H
#include "cuphead_start_fx_file_3ds.h"
#include "cuphead_opening_camera_pass_3ds.h"
#include "cuphead_opening_targets_3ds.h"
#include "cuphead_opening_draw_3ds.h"

typedef struct CupOpeningStartupMount3ds {
    const struct CupOpeningStartupMount3ds *owner;
    CupOriginalDeviceBootServices *services;
    CupOpeningDraw3ds *draw;
    CupOpeningSurfaces3ds *surfaces;
    void *observation_context;
    CupOpeningObservePreEffectClear3ds observe_before_effect;
    CupOpeningBeforeEffectDraw render_before_effect;
    CupOpeningBeforeEffectSettle settle_before_effect;
    uint32_t generation,direct_pending;
    uint8_t unmounting,closed;
    CupStartFxFile3ds file;
    CupStartFxTextureCache cache;
    CupOpeningCameraPass3ds pass;
    CupOpeningTargets3ds registry;
    CupOpeningTargetLease lease;
} CupOpeningStartupMount3ds;

typedef struct {
    void *context;
    CupOpeningDescribeCameraSource describe;
    CupOpeningAttestPlain attest_plain;
    CupOpeningResolveTargets resolve;
    const CupStartFxRender *unity;
    CupOpeningSubmitCpu *cpu;
    CupOpeningFxViews *views;
    unsigned char **wrappers;
    uint32_t capacity;
    /* Complete same-frame observation, independent of the effect clone
     * and authored forest. Unobserved or non-clear-only passes refuse. */
    CupOpeningObservePreEffectClear3ds observe_before_effect;
    void *observation_context; /* independent of camera-route context */
    /* Alternative: submit the live original camera pass, including any
     * required geometry, into the bound C3D target. Mutually exclusive with
     * observe_before_effect. Refuse incomplete passes; no clear fallback.
     * Uses the same independent context above. */
    CupOpeningBeforeEffectDraw render_before_effect;
    CupOpeningBeforeEffectSettle settle_before_effect;
} CupOpeningStartupOps3ds;

static inline int cup_opening_startup_before_effect_valid(const CupOpeningStartupOps3ds *ops)
{
    return ops && (!!ops->observe_before_effect!=!!ops->render_before_effect) &&
        (!!ops->render_before_effect==!!ops->settle_before_effect);
}

/* One-shot, initially zero mount owned by the original startup provider.
 * Opens the generated private Screen-FX sidecar, mounts its deferred borrow
 * in the exact game's Start service, then mounts the real effect-camera
 * target lease. No frame or Unity callback runs here. Install the material
 * resource owner and original effects chain after success. This transaction
 * also installs the pre-effect presenter on the same offscreen owner; do
 * not supply or replace svc->draw_before_effect separately.
 *
 * Keep this mount, its actual services table and all borrowers stable until
 * SDK shutdown. On failed mount no frame services are published; call the
 * same unmount to retire any partial borrowers before releasing storage.
 * Do not reuse the mount for another startup. */
int cup_original_opening_startup_mount_3ds(CupOpeningStartupMount3ds *,
    CupOriginalDeviceBoot *,CupOriginalDeviceBootServices *,CupOpeningDraw3ds *,
    CupOpeningSurfaces3ds *,const CupOpeningStartupOps3ds *);
/* Only after the engine stopped scheduling opening work. Drain the exact
 * queue before detaching the registry and file; retain remaining borrowers
 * on refusal. Does not close the separately owned page bank or surfaces.
 * Call before either is destroyed. Idempotent after success. */
int cup_original_opening_startup_unmount_3ds(CupOpeningStartupMount3ds *);
#endif
