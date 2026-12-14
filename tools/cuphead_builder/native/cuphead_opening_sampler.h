#ifndef CUPHEAD_OPENING_SAMPLER_H
#define CUPHEAD_OPENING_SAMPLER_H
#include <stddef.h>
#include <stdint.h>

enum { CUP_OPENING_WRAP=1, CUP_OPENING_MIRROR=2, CUP_OPENING_CLAMP=3,
       CUP_OPENING_MIRROR_ONCE=5 };
enum { CUP_OPENING_POINT=1, CUP_OPENING_LINEAR=2 };

typedef struct {
    const uint8_t *pixels; /* immutable row-major RGBA8 UNORM, already in sampling orientation */
    size_t bytes,stride;
    uint32_t width,height;
} CupOpeningMip;

typedef struct {
    const CupOpeningMip *mips;
    uint8_t count, wrap_u, wrap_v, min_filter, mag_filter, mip_filter;
} CupOpeningSampler;

/* Implicit derivatives, min/mag choice and any sampler LOD bias are supplied
 * by the authentic draw provider. This layer does not guess them. Only linear
 * RGBA8 is supported; packed PICA, BC, sRGB and other view types need conversion. */
int cup_opening_sample_rgba8(const CupOpeningSampler *,float u,float v,
                             float lod,uint32_t magnify,uint32_t rgba[4]);

typedef struct {
    CupOpeningSampler view;
    uint32_t texture,sampler;
} CupOpeningSampleSite;
typedef struct {
    const CupOpeningSampleSite *sites; /* exact generated pass sites in instruction order */
    uint32_t count;
    void *context;
    int (*lod)(void *,uint32_t site,float u,float v,float *lod,uint32_t *magnify);
} CupOpeningBoundSampler;
/* Signature matches CupOpeningFragmentSample. Caller owns the draw and mips. */
int cup_opening_sample_bound(void *,uint32_t site,uint32_t texture,uint32_t sampler,
                             float u,float v,uint32_t rgba[4]);
#endif
