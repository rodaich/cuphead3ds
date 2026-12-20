#ifndef CUPHEAD_OPENING_BLUR_SOURCE_H
#define CUPHEAD_OPENING_BLUR_SOURCE_H
#include "cuphead_opening_grain_source.h"

typedef struct {
    uint32_t blur_size, iterations;
    uint8_t shader_key[CUP_OPENING_SHADER_KEY_BYTES];
} CupOpeningBlurSource;
extern const CupOpeningBlurSource cup_original_opening_blur_source;

/* Install authored fields only on the exact registered, unpublished clone.
 * The supplied resolver must authenticate the separately compiled BlurGamma
 * shader (not the grain shader), and retain its wrapper this generation. */
int cup_opening_blur_hydrate(uint32_t,unsigned char *,const CupOpeningBlurSource *,
                             CupOpeningShaderResolve,void *);
#endif
