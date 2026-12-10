#ifndef CUPHEAD_BOXCAST_REPLAY_H
#define CUPHEAD_BOXCAST_REPLAY_H
#include <stdint.h>

/* Reference-capture transport only. Does not simulate Unity physics.
 * Float32 words are origin.xy, size.xy, angle, direction.xy, distance. */
typedef struct { uint32_t words[8], layer_mask; } CupBoxCastQuery;
/* Build a query from the scoped provider ABI, preserving binary32 bits. */
int cup_boxcast_query_pack(CupBoxCastQuery *out, const uint32_t origin[2], const uint32_t size[2],
                           float angle, const uint32_t direction[2], float distance, uint32_t layer_mask);
/* Original RaycastHit2D: centroid.xy, point.xy, normal.xy, distance, fraction,
 * then the managed collider reference. Order is the original returned order. */
typedef struct {
    uint32_t words[8];
    unsigned char *collider;
    uint32_t collider_tag;
} CupBoxCastHit;
enum { CUP_CAST_NONALLOC = 0, CUP_CAST_SINGLE = 1 };
typedef struct {
    CupBoxCastQuery query;
    const CupBoxCastHit *hits;
    uint32_t count, kind;
} CupOriginalBoxCast;
typedef struct {
    const CupOriginalBoxCast *casts;
    uint32_t tick, count, consumed, arena_generation;
    int valid;
} CupBoxCastReplay;

int cup_boxcast_replay_init(CupBoxCastReplay *replay, uint32_t tick,
                            const CupOriginalBoxCast *casts, uint32_t count);
/* Output is unchanged on rejection. Rejection invalidates the tick. */
int cup_boxcast_replay_read(CupBoxCastReplay *replay, uint32_t tick, const CupBoxCastQuery *query,
                            unsigned char *hit_array, uint32_t array_tag, uint32_t *hit_count);
/* A single-result query has exactly one captured return value, even a miss.
 * Raw words and reference are separate; never chooses a multi-hit winner.
 * The scoped miss is an explicit record of the zero default value and null collider/tag. */
int cup_boxcast_replay_read_single(CupBoxCastReplay *replay, uint32_t tick, const CupBoxCastQuery *query,
                                   uint32_t raw_words[8], unsigned char **collider);
int cup_boxcast_replay_finish(const CupBoxCastReplay *replay);
#endif
