#ifndef CUPHEAD_OPENING_EFFECTS_3DS_H
#define CUPHEAD_OPENING_EFFECTS_3DS_H
#include "cuphead_opening_camera_pass_3ds.h"
#include "cuphead_opening_effect_chain.h"

typedef struct CupOpeningEffects3ds {
    const struct CupOpeningEffects3ds *owner;
    CupOpeningCameraPass3ds *pass;
    CupOpeningEffectChain chain;
} CupOpeningEffects3ds;

/* After camera mount, before binding the startup frame services, install the
 * original ordered effect transaction and publish CheckResources from the
 * same Grain owner bound to the split clone and lifecycle. The caller
 * cannot supply a different resource callback. Does not reserve or render.
 * The renderer supplies observed order, retained intermediate views and real
 * original per-effect steps. The platform owns final scanout staging. */
int cup_original_opening_effects_3ds_bind(CupOpeningEffects3ds *,CupOpeningCameraPass3ds *,
    const CupOpeningCameraLifecycle *,const CupOpeningChainOps *,CupOpeningSceneFrameServices *);
#endif
