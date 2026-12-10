#ifndef CUPHEAD_BOXCAST_REPLAY_H
#define CUPHEAD_BOXCAST_REPLAY_H
#include <stdint.h>

/* Reference-capture transport only. Does not simulate Unity physics.
 * Float32 words are origin.xy, size.xy, angle, direction.xy, distance. */
typedef struct { uint32_t words[8], layer_mask; } CupBoxCastQuery;
/* Original RaycastHit2D: centroid.xy, point.xy, normal.xy, distance, fraction,
 * then the managed collider reference. Order is the original returned order. */
typedef struct {
    uint32_t words[8];
    unsigned char *collider;
    uint32_t collider_tag;
} CupBoxCastHit;
typedef struct {
    CupBoxCastQuery query;
    const CupBoxCastHit *hits;
    uint32_t count;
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
int cup_boxcast_replay_finish(const CupBoxCastReplay *replay);
#endif
