#ifndef CUPHEAD_FIXED_REPLAY_H
#define CUPHEAD_FIXED_REPLAY_H
#include <stdint.h>

/* Inputs already sampled at a game tick by the reference platform.
 * No attempt is made to infer Unity GetButtonDown from 3DS render frames. */
typedef struct {
    uint32_t held, down, up;
    uint32_t horizontal_bits, vertical_bits;
} CupFixedInput;
typedef int (*CupGameFixedStep)(void *owner, uint32_t tick,
                               uint32_t fixed_seconds_bits, const CupFixedInput *input);

typedef struct {
    uint32_t next, remaining, fixed_seconds_bits;
    int valid, dispatching;
} CupFixedReplay;

/* A contiguous capture, starting at first_tick. Timestep is the original
 * Unity TimeManager binary32 value, not a guessed frame rate. */
int cup_fixed_replay_init(CupFixedReplay *replay, uint32_t first_tick,
                          uint32_t tick_count, uint32_t fixed_seconds_bits);
int cup_fixed_replay_step(CupFixedReplay *replay, uint32_t tick, const CupFixedInput *input,
                          CupGameFixedStep step, void *owner);
int cup_fixed_replay_finish(const CupFixedReplay *replay);
#endif
