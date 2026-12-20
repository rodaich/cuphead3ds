#ifndef CUPHEAD_OPENING_FX_MATERIAL_OWNER_H
#define CUPHEAD_OPENING_FX_MATERIAL_OWNER_H

#include "cuphead_opening_fragment.h"
#include "cuphead_opening_grain_source.h"
#include "cuphead_start_fx_resources.h"
#include "cuphead_opening_render_draw.h"
#include "cuphead_opening_blur_source.h"
#include "cuphead_opening_blur_kernels.h"

typedef struct {
    uint8_t shader[32],vertices[3][32],fragments[3][32];
} CupOpeningFxShaderIdentity;
extern const CupOpeningFxShaderIdentity cup_original_opening_shader_identity;

typedef struct {
    void *context;
    /* Capability and animation come from the running, verified backend.
     * availability distinguishes a valid unsupported query from failure. */
    int (*supports_render_texture_format)(void *,uint32_t,uint32_t *);
    int (*graphics_shader_level)(void *,int32_t *);
    int (*supports_compute_shaders)(void *,uint32_t *);
    int (*supports_image_effects)(void *,uint32_t *);
    int (*availability)(void *,uint32_t,const CupOpeningFxShaderIdentity *,uint32_t *);
    int (*start_animation)(void *,unsigned char *,unsigned char *);
} CupOpeningFxMaterialBackend;

typedef struct {
    uint8_t shader[32],vertices[CUP_OPENING_BLUR_PASS_COUNT][32],fragments[CUP_OPENING_BLUR_PASS_COUNT][32];
} CupOpeningBlurShaderIdentity;
extern const CupOpeningBlurShaderIdentity cup_original_opening_blur_shader_identity;

typedef struct {
    void *context;
    int (*supports_render_texture_format)(void *,uint32_t,uint32_t *);
    int (*graphics_shader_level)(void *,int32_t *);
    int (*supports_compute_shaders)(void *,uint32_t *);
    int (*supports_image_effects)(void *,uint32_t *);
    int (*availability)(void *,uint32_t,const CupOpeningBlurShaderIdentity *,uint32_t *);
} CupOpeningBlurMaterialBackend;

typedef struct CupOpeningFxMaterialOwner {
    const struct CupOpeningFxMaterialOwner *owner;
    CupOpeningFxMaterialBackend backend;
    const CupOpeningFxShaderIdentity *identity;
    const CupOpeningBlurShaderIdentity *blur_identity;
    int (*blur_availability)(void *,uint32_t,const CupOpeningBlurShaderIdentity *,uint32_t *);
    unsigned char *shader;
    uint32_t generation;
    uint8_t busy;
    CupStartFxInitialize lifecycle;
    CupStartFxResources resources;
} CupOpeningFxMaterialOwner;

/* One owner for the original Screen-FX shader and its Cartoon CPU pass pack.
 * Generated manifest/compiled tables/owner must outlive one arena generation.
 * No frame/target or GPU capabilities are inferred by this binding. */
int cup_opening_fx_material_owner_bind(CupOpeningFxMaterialOwner *,uint32_t,
    const CupOpeningFxShaderIdentity *,const CupOpeningGrainSource *,
    const CupOpeningFragmentPass vertices[3],const CupOpeningFragmentPass fragments[3],
    const CupOpeningFxMaterialBackend *);
int cup_original_opening_fx_material_owner_bind(CupOpeningFxMaterialOwner *,uint32_t,
    const CupOpeningFxMaterialBackend *);
int cup_opening_fx_material_owner_shader(void *,uint32_t,const uint8_t *,unsigned char **);
int cup_opening_fx_material_owner_flags(const CupOpeningFxMaterialOwner *,const unsigned char *,uint32_t *);
/* Call Start only from the real component Start scheduler. Render uses the
 * same owner, but does not schedule Start or substitute a plain pass. */
int cup_opening_fx_material_owner_start(CupOpeningFxMaterialOwner *,unsigned char *);
int cup_opening_fx_material_owner_check(void *,unsigned char *,uint32_t *);
int cup_opening_fx_material_owner_render(CupOpeningFxMaterialOwner *,CupOpeningRenderResources *);
/* A separate owner and exact four-pass program are required for BlurGamma. */
int cup_opening_blur_material_owner_bind(CupOpeningFxMaterialOwner *,uint32_t,
    const CupOpeningBlurShaderIdentity *,const CupOpeningBlurSource *,
    const CupOpeningFragmentPass [4],const CupOpeningFragmentPass [4],const CupOpeningBlurMaterialBackend *);
int cup_original_opening_blur_material_owner_bind(CupOpeningFxMaterialOwner *,uint32_t,
    const CupOpeningBlurMaterialBackend *);
int cup_opening_blur_material_owner_has_shader(const CupOpeningFxMaterialOwner *,const unsigned char *);
int cup_opening_blur_material_owner_matches(const CupOpeningFxMaterialOwner *,
    const unsigned char *effect,const unsigned char *material);
int cup_opening_blur_material_owner_start(CupOpeningFxMaterialOwner *,unsigned char *);
int cup_opening_blur_material_owner_check(void *,unsigned char *,uint32_t *);
#endif
