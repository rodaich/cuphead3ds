#ifndef CUPHEAD_OPENING_FRAGMENT_H
#define CUPHEAD_OPENING_FRAGMENT_H
#include <stdint.h>

typedef struct { uint16_t slot, vector, lane; } CupOpeningFragmentWord;

/* Filtering/LOD/derivatives and authored resource selection are responsibilities
 * of the owner, not of the generated arithmetic. 'site' identifies the exact
 * declaration/usage ordinal within this pass, including repeated texture pairs. */
typedef int (*CupOpeningFragmentSample)(void *,uint32_t site,uint32_t texture,
    uint32_t sampler,float u,float v,uint32_t rgba[4]);
typedef int (*CupOpeningFragmentEval)(const uint32_t *varyings,const uint32_t *constants,
    CupOpeningFragmentSample sample,void *ctx,uint32_t rgba[4]);

typedef struct {
    const CupOpeningFragmentWord *varyings,*constants;
    uint16_t varying_count,constant_count;
    CupOpeningFragmentEval eval;
    /* Exact source DXBC, carried from the independently lowered program.
       Both original stages carry a digest; synthetic kernels may omit it. */
    const uint8_t *source_sha256;
} CupOpeningFragmentPass;

/* Generated exclusively from the original private builder input. The owner
 * allocates exact packed span lengths from this table and uses binary32 words. */
extern const CupOpeningFragmentPass cup_original_opening_fragments[3];
#endif
