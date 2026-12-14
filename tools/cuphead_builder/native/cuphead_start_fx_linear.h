#ifndef CUPHEAD_START_FX_LINEAR_H
#define CUPHEAD_START_FX_LINEAR_H
#include "cuphead_opening_sampler.h"
#include "cuphead_start_fx_payload.h"

#define CUP_START_FX_LINEAR_MIPS 15u
typedef struct {
    CupOpeningMip mips[CUP_START_FX_LINEAR_MIPS];
    uint32_t count;
} CupStartFxLinearTexture;

/* Input and output storage must be disjoint and exclusively owned. Decode
 * BC3_UNORM without a flip. Source color layout/orientation are chosen by
 * the render owner; no sRGB conversion or premultiplication is applied. */
int cup_start_fx_decode_bc3(const void *encoded,uint32_t bytes,uint32_t width,uint32_t height,
    uint32_t mips,void *rgba,uint32_t capacity,CupStartFxLinearTexture *out);
/* Private archive already contains verified BC3 after original Crunch restore.
 * Existing wrapper/epoch and SHA checks run before any decoded view is visible. */
int cup_start_fx_open_linear_texture(CupStartFxPayload *,const unsigned char *,
    void *encoded,uint32_t encoded_capacity,void *rgba,uint32_t rgba_capacity,
    CupStartFxLinearTexture *);
#endif
