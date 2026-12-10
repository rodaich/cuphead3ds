#ifndef CUPHEAD_REWIRED_AXES_H
#define CUPHEAD_REWIRED_AXES_H

#include "cuphead_fixed_replay.h"

/* One verified Rewired.Player receiver. Zero-initialize before binding.
 * Single-threaded; a replay callback borrows this state only for one tick. */
typedef struct {
    const unsigned char *receiver;
    uint32_t tag, generation, active_tick, bits[2];
    int active, fault;
} CupReplayAxes;

typedef int (*CupAxisGameStep)(void *owner, CupReplayAxes *axes, uint32_t tick,
                               uint32_t fixed_seconds_bits, const CupFixedInput *input);

int cup_replay_axes_bind(CupReplayAxes *axes, const unsigned char *receiver, uint32_t type_tag);
int cup_replay_axes_step(CupReplayAxes *axes, CupFixedReplay *replay, uint32_t tick,
                         const CupFixedInput *input, CupAxisGameStep body, void *owner);
/* Exact original Rewired actions: 0 horizontal, 1 vertical. No quantization.
 * On failure the output is untouched; a bad in-tick query fails the replay. */
int cup_replay_axes_get(CupReplayAxes *axes, const unsigned char *receiver, uint32_t tick,
                        uint32_t action, uint32_t *out);
#endif
