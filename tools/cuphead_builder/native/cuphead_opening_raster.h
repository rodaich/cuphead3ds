#ifndef CUPHEAD_OPENING_RASTER_H
#define CUPHEAD_OPENING_RASTER_H
#include "cuphead_opening_fragment.h"
#include "cuphead_opening_sample_routes.h"

#define CUP_OPENING_RASTER_WORDS 64u
typedef struct {
    /* Exact post-vertex words in fragment ABI order: TL, TR, BL, BR. */
    const uint32_t *corners[4],*constants;
    uint32_t varying_count,constant_count;
    uint8_t diagonal; /* 0=TR to BL, 1=TL to BR */
} CupOpeningScreenQuad;

typedef struct {
    uint8_t *rgba;
    uint32_t width,height,stride;
    size_t bytes;
} CupOpeningRasterSurface;

typedef struct {
    const uint8_t *rgba;
    uint32_t width,height,stride,epoch;
    size_t bytes;
} CupOpeningRasterPrior;

/* Restricted original Blit path. The owner must prove fullscreen viewport
 * coverage, equal positive clip W, center (non-centroid) interpolants, an
 * unblended linear RGBA8 target, and no depth/stencil/culling/MSAA/discard.
 * Single-level views with identical min/mag filters make implicit LOD immaterial.
 * Output is unpublished scratch: discard it entirely on any failure. */
int cup_opening_raster_quad(const CupOpeningFragmentPass *,const CupOpeningScreenQuad *,
    const CupOpeningPreparedSamples *,uint32_t epoch,CupOpeningRasterSurface *);
/* Color overwrite with a verified restricted RGBA write mask (bit 0 is R).
 * An immutable old target from the same draw epoch is required for partial masks. */
int cup_opening_raster_quad_masked(const CupOpeningFragmentPass *,const CupOpeningScreenQuad *,
    const CupOpeningPreparedSamples *,uint32_t epoch,CupOpeningRasterSurface *,
    uint32_t write_mask,const CupOpeningRasterPrior *);
#endif
