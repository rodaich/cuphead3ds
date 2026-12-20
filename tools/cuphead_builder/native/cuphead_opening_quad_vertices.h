#ifndef CUPHEAD_OPENING_QUAD_VERTICES_H
#define CUPHEAD_OPENING_QUAD_VERTICES_H
#include "cuphead_opening_raster.h"

/* CPU vertex routines emit 4 D3D11 clip words then the exact PS varying lanes.
 * Same packed input/constant word ABI as the CPU fragment code; samples unused. */
extern const CupOpeningFragmentPass cup_original_opening_cpu_vertices[3];

typedef struct {
    const uint32_t *corner_inputs[4],*constants;
    uint32_t input_count,constant_count;
} CupOpeningBlitVertexInputs;
typedef struct {
    uint32_t corners[4][CUP_OPENING_RASTER_WORDS];
    uint32_t count;
} CupOpeningBlitVaryings;
typedef struct {
    const uint32_t *vertices[6];
    uint32_t vertex_count,input_count;
    uint8_t triangles[6];  /* two original triangle-list primitives; local indices */
} CupOpeningBlitTopology;
typedef struct {
    CupOpeningBlitVaryings varyings;
    uint8_t diagonal;
} CupOpeningRasterGeometry;

/* Evaluate actual IA rows first, then reorder exact clip-space corners.
 * Verify two nondegenerate triangles and their common diagonal. Duplicate
 * unindexed corners must have identical post-vertex live lanes and depth. */
int cup_opening_eval_blit_ia(uint32_t pass,const CupOpeningBlitTopology *,
    const uint32_t *constants,uint32_t constant_count,CupOpeningRasterGeometry *);

int cup_opening_eval_blit_program(const CupOpeningFragmentPass *vertex,const CupOpeningFragmentPass *pixel,
    const CupOpeningBlitTopology *,const uint32_t *,uint32_t,CupOpeningRasterGeometry *);

/* Uses original input assembly data provided by the Blit owner; no synthetic
 * quad positions, default matrices or near-edge orthographic guesses. */
int cup_opening_eval_blit_vertices(uint32_t pass,const CupOpeningBlitVertexInputs *,
                                   CupOpeningBlitVaryings *);
#endif
