#ifndef CUPHEAD_ARENA_FRESH_INTERNAL_H
#define CUPHEAD_ARENA_FRESH_INTERNAL_H

#include <stdint.h>

#define CUP_ARENA_FRESH_LIMIT 256u
typedef struct { uint32_t tag, size; } CupArenaFreshSpec;
typedef int (*CupArenaFreshPublisher)(unsigned char *const *, uint32_t, void *);

/* Internal, single-threaded structural publication only. The publisher may
 * inspect fresh handles, but must not invoke lifecycle or external hooks.
 * It must either publish all registries and return 1, or retain no handles
 * and leave every published registry unchanged on 0. Do not call recursively.
 * Ordinary allocation and rebinding are refused during publication. */
int cup_rt_publish_fresh_batch(uint32_t expected_generation,
                              const CupArenaFreshSpec *specs, uint32_t count,
                              CupArenaFreshPublisher publish, void *context);

#endif
