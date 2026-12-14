#ifndef CUPHEAD_OPENING_UNIFORM_SOURCE_H
#define CUPHEAD_OPENING_UNIFORM_SOURCE_H
#include "cuphead_opening_vertex_pack.h"
typedef struct {
    const char *buffer, *variable;
    uint16_t byte_offset;
} CupOpeningNamedLane;
typedef struct {
    uint16_t buffer, vector;
    CupOpeningNamedLane lanes[4];
} CupOpeningNamedRow;
typedef struct {
    const CupOpeningNamedRow *rows;
    uint32_t count;
} CupOpeningNamedPass;
extern const CupOpeningNamedPass cup_original_opening_named[CUP_OPENING_VERTEX_PASSES];

typedef int (*CupOpeningNamedWord)(void *ctx, uint32_t pass, const char *buffer,
                                  const char *variable, uint32_t byte_offset,
                                  uint32_t *word);
/* A single draw's context, confined to the owning render thread. No fallback
 * value is supplied for live lanes: the owning frame must provide each word. */
typedef struct {
    void *ctx;
    CupOpeningVertexEpoch epoch;
    CupOpeningNamedWord word;
    uint32_t expected_epoch;
    uint8_t reading;
} CupOpeningNamedSource;
uint32_t cup_opening_named_epoch(void *source);
int cup_opening_named_read(void *source, uint32_t pass, uint32_t buffer,
                           uint32_t vector, uint32_t out_xyzw[4]);
#endif
