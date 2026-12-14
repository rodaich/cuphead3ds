#ifndef CUPHEAD_START_FX_SAMPLER_H
#define CUPHEAD_START_FX_SAMPLER_H
#include "cuphead_opening_sampler.h"
#include "cuphead_start_fx_payload.h"

typedef struct {
    uint32_t mip_bias_bits;
    uint8_t filter,aniso,wrap_u,wrap_v,wrap_w,color_space;
} CupStartFxSamplerRow;
typedef struct {
    const char *bundle_sha256;
    const CupStartFxSamplerRow *rows;
    uint32_t count;
} CupStartFxSamplerCatalog;
extern const CupStartFxSamplerCatalog cup_original_screen_fx_samplers;

/* Resolve the original serialized settings for this exact live texture wrapper.
 * Do not use to override a different explicitly bound shader sampler. */
int cup_start_fx_read_sampler(const CupStartFxPayload *,const unsigned char *,
                              CupStartFxSamplerRow *out);
/* Translate the stock Unity filter and wrap enums. Caller first authenticates
 * shader sampler inheritance, effective color space and actual mip views.
 * Does not implement anisotropic filtering; leaves LOD bias to draw owner. */
int cup_start_fx_apply_sampler(const CupStartFxSamplerRow *,CupOpeningSampler *view);
#endif
