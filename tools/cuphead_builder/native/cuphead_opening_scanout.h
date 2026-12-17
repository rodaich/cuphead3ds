#ifndef CUPHEAD_OPENING_SCANOUT_H
#define CUPHEAD_OPENING_SCANOUT_H
#include "cuphead_opening_raster.h"
#define CUP_OPENING_SCANOUT_W 400u
#define CUP_OPENING_SCANOUT_H 240u
#define CUP_OPENING_SCANOUT_RGBA_BYTES (CUP_OPENING_SCANOUT_W*CUP_OPENING_SCANOUT_H*4u)
#define CUP_OPENING_SCANOUT_BYTES (CUP_OPENING_SCANOUT_W*CUP_OPENING_SCANOUT_H*3u)

/* Citro3D direct clear word for an already verified linear GPU_RB_RGBA8
 * target. Caller supplies final RGBA8 bytes; this neither quantizes color
 * nor admits a camera pass or provides a depth/stencil clear word. */
static inline uint32_t cup_opening_c3d_clear_rgba8(uint8_t r,uint8_t g,uint8_t b,uint8_t a)
{
    return (uint32_t)r<<24 | (uint32_t)g<<16 | (uint32_t)b<<8 | (uint32_t)a;
}

/* Restricted native GPU_RB_DEPTH24_STENCIL8 clear. These are native
 * numeric endpoints, not D3D/Unity depth or semantic near/far. Zero enum
 * means no attestation. Stencil is the original, independently observed byte.
 * Layout was exercised by positive/negative GPU tests in Azahar. */
enum {
    CUP_OPENING_D24_NATIVE_ZERO=1u,
    CUP_OPENING_D24_NATIVE_MAX=2u
};
static inline int cup_opening_c3d_clear_d24s8(uint32_t endpoint,uint8_t stencil,uint32_t *out)
{
    if (!out || (endpoint!=CUP_OPENING_D24_NATIVE_ZERO && endpoint!=CUP_OPENING_D24_NATIVE_MAX))
        return 0;
    *out=(uint32_t)stencil<<24 | (endpoint==CUP_OPENING_D24_NATIVE_MAX?0xffffffu:0u);
    return 1;
}

/* Direct top-screen output for the completed, top-first RGBA8 CPU Blit.
   libctru BGR8 stores each logical column bottom-to-top. No resampling,
   color transform, blending, or in-place conversion. */
int cup_opening_pack_bgr_top(const CupOpeningRasterSurface *,uint8_t *,size_t);
/* The 240x400 GX linear RGBA8 transfer stores bytes A,B,G,R. Only
   use for a camera drawn with the top-screen quarter-turn viewport: raw
   column=239-y, raw row=x. Writes top-first RGBA8 without resampling. */
int cup_opening_unpack_tilted_gx(const uint8_t *,size_t,CupOpeningRasterSurface *);
enum {
    CUP_OPENING_PLAIN_FULL_VIEWPORT=1u, CUP_OPENING_PLAIN_LINEAR_RGBA8=2u,
    CUP_OPENING_PLAIN_IDENTITY_TEXELS=4u, CUP_OPENING_PLAIN_NO_OUTPUT_TESTS=8u,
    CUP_OPENING_PLAIN_REPLACE_RGBA=16u, CUP_OPENING_PLAIN_PROOF=31u
};
/* Restricted original plain Blit: proof must come from the actual native
 * same-draw provider. Copies all four bytes only for exact 1:1 pixel/texel
 * alignment and identical logical row order, never a resampling fallback. */
int cup_opening_copy_identity_rgba(const CupOpeningRasterSurface *,CupOpeningRasterSurface *,uint32_t proof);
#endif
