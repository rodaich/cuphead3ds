#ifndef CUPHEAD_OPENING_VERTEX_PACK_H
#define CUPHEAD_OPENING_VERTEX_PACK_H
#include <stdint.h>

#define CUP_OPENING_VERTEX_PASSES 3u
#define CUP_OPENING_VERTEX_UNIFORMS 96u

typedef struct {
    uint16_t buffer, vector;
} CupOpeningVertexUniform;

typedef struct {
    const uint32_t *words;
    const CupOpeningVertexUniform *uniforms;
    uint32_t num_words, num_uniforms;
} CupOpeningVertexSpec;

/* Generated in the user's private builder, never sourced from an SD path.
 * The C arrays are static word-aligned outputs of the pinned assembler. */
extern const CupOpeningVertexSpec cup_original_opening_vertex_specs[CUP_OPENING_VERTEX_PASSES];

typedef uint32_t (*CupOpeningVertexEpoch)(void *ctx);
typedef int (*CupOpeningVertexRead)(void *ctx, uint32_t pass,
                                   uint32_t buffer, uint32_t vector, uint32_t out_xyzw[4]);

typedef struct {
    const CupOpeningVertexSpec *spec;
    uint32_t epoch, pass;
    uint32_t uniform_words[CUP_OPENING_VERTEX_UNIFORMS][4];
} CupOpeningVertexDraw;

/* Returns only the corresponding validated static builder entry. */
const CupOpeningVertexSpec *cup_opening_vertex_spec(uint32_t pass);

/* Resolves every live DXBC uniform to the emitted PICA c-register (row ordinal).
 * Failed/missing/stale opens do not publish any partial draw. No GPU state is
 * touched here; the caller checks the epoch and owns program/draw lifetimes. */
int cup_opening_vertex_stage(uint32_t pass, uint32_t expected_epoch,
                             CupOpeningVertexEpoch epoch, CupOpeningVertexRead read,
                             void *ctx, CupOpeningVertexDraw *out);
#endif
