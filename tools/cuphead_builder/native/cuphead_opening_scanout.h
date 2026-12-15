#ifndef CUPHEAD_OPENING_SCANOUT_H
#define CUPHEAD_OPENING_SCANOUT_H
#include "cuphead_opening_raster.h"
#define CUP_OPENING_SCANOUT_W 400u
#define CUP_OPENING_SCANOUT_H 240u
#define CUP_OPENING_SCANOUT_RGBA_BYTES (CUP_OPENING_SCANOUT_W*CUP_OPENING_SCANOUT_H*4u)
#define CUP_OPENING_SCANOUT_BYTES (CUP_OPENING_SCANOUT_W*CUP_OPENING_SCANOUT_H*3u)

/* Direct top-screen output for the completed, top-first RGBA8 CPU Blit.
   libctru BGR8 stores each logical column bottom-to-top. No resampling,
   color transform, blending, or in-place conversion. */
int cup_opening_pack_bgr_top(const CupOpeningRasterSurface *,uint8_t *,size_t);
/* The 240x400 GX linear RGBA8 transfer stores bytes A,B,G,R. Only
   use for a camera drawn with the top-screen quarter-turn viewport: raw
   column=239-y, raw row=x. Writes top-first RGBA8 without resampling. */
int cup_opening_unpack_tilted_gx(const uint8_t *,size_t,CupOpeningRasterSurface *);
#endif
