#ifndef CUPHEAD_OPENING_EFFECT_TARGETS_3DS_H
#define CUPHEAD_OPENING_EFFECT_TARGETS_3DS_H
#include "cuphead_opening_effects_3ds.h"
#include "cuphead_opening_targets_3ds.h"
#include "cuphead_opening_blur_pool.h"
#include "cuphead_opening_blur_state.h"

enum { CUP_OPENING_RT_LINEAR_RGBA8=1u,CUP_OPENING_RT_ORDINARY_2D=2u,
       CUP_OPENING_RT_SAMPLER_COHERENT=4u,CUP_OPENING_RT_PROOF=7u };
typedef struct {
    CupOpeningChainTarget target;
    uint32_t generation,epoch,frame,revision;
    uint32_t width,height,format,proof;
    uint8_t filter,wrap_u,wrap_v; /* Unity FilterMode 0=Point,1=Bilinear; Unity TextureWrapMode numeric values */
} CupOpeningRtState3ds;

/* The original renderer supplies observed order and live draw state, not a
 * guessed order. The descriptors belong to this synchronous draw and must
 * not be retained. Only the supplied destination may receive output.
 * None of these callbacks may stage scanout or swap the display. */
typedef struct {
    void *context;
    int (*observe)(void *,const CupOpeningSceneTargets *,uint8_t *count,uint8_t order[2]);
    /* Attest the original Grain plain branch for this pair (which might
       include intermediate); called only when original logic selects it. */
    int (*grain_plain)(void *,const CupOpeningChainStep *,uint32_t *proof);
    int (*blur)(void *,const CupOpeningChainStep *,const CupOpeningRasterSurface *,
                const CupOpeningRasterSurface *,CupOpeningBlurRender **,CupOpeningBlurSubmit **);
    CupOpeningBlurPool *blur_temporary;
    CupOpeningFxMaterialOwner *blur_material;
    /* Actual PlayerData CLR static and get_Data; do not initialize save
       data for the original out-of-game return. */
    int (*player_in_game)(void *,uint32_t *);
    int (*player_data)(void *,unsigned char **);
    /* Exact live properties of the source and inter-effect wrappers; proof
       is scoped to the current original camera binding and row storage. */
    int (*describe_target)(void *,const CupOpeningSceneTargets *,const CupOpeningChainTarget *,
                           CupOpeningRtState3ds *);
    /* Original Texture.set_filterMode on the exact live managed wrapper.
       Validate the current ticket, backing and prior state; mutate that
       wrapper only. Its independent describe_target must read the result,
       not an expected value from the managed call. */
    int (*set_target_filter)(void *,const CupOpeningSceneTargets *,const CupOpeningRtState3ds *,uint32_t);
    /* Optional separate owner for the sampled RenderTexture callbacks. */
    void *target_context;
} CupOpeningEffectRenderer3ds;

struct CupOpeningGrainScope3ds;

typedef struct CupOpeningEffectTargets3ds {
    const struct CupOpeningEffectTargets3ds *owner;
    CupOpeningCameraPass3ds *pass;
    CupOpeningTargets3ds *registry;
    CupOpeningEffectRenderer3ds renderer;
    unsigned char *intermediate_texture;
    CupOpeningRasterSurface intermediate,source,destination;
    CupOpeningSceneTargets ticket;
    CupOpeningChainPlan issued;
    CupOpeningRtState3ds source_state,intermediate_state;
    struct CupOpeningGrainScope3ds *grain;
    uint8_t consumed,leased,busy,failed;
} CupOpeningEffectTargets3ds;

/* Intermediate is dedicated persistent storage and a real RenderTexture
 * wrapper owned by the provider. It cannot be the Blur internal temporary.
 * The per-frame lease gates reads/writes; ownership stays with the provider
 * and outlives the bound camera services. Out is consumed by effects_bind. */
int cup_opening_effect_targets_3ds_bind_live(CupOpeningEffectTargets3ds *,CupOpeningCameraPass3ds *,
    CupOpeningTargets3ds *,unsigned char *,const CupOpeningRasterSurface *,
    const CupOpeningEffectRenderer3ds *,CupOpeningChainOps *);
int cup_opening_effect_targets_3ds_matches(const CupOpeningChainOps *,const CupOpeningCameraPass3ds *,
    const CupOpeningCameraLifecycle *);
/* Renderer capture or prior-color owner can read the exact scoped Grain
 * pair while the mounted CPU submission owns its ticket. */
int cup_opening_effect_targets_3ds_grain_views(CupOpeningEffectTargets3ds *,const CupOpeningCpuTicket *,
    CupOpeningRasterSurface *source,CupOpeningRasterSurface *destination);
#endif
