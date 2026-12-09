#include "cuphead_fixed_replay.h"

static int finite_bits(uint32_t bits)
{
    return (bits & 0x7f800000u) != 0x7f800000u;
}

int cup_fixed_replay_init(CupFixedReplay *replay, uint32_t first_tick,
                          uint32_t tick_count, uint32_t fixed_seconds_bits)
{
    if (!replay)
        return 0;
    replay->valid = 0;
    replay->dispatching = 0;
    if (!tick_count || tick_count - 1 > UINT32_MAX - first_tick ||
        fixed_seconds_bits < 0x00800000u || fixed_seconds_bits > 0x3f800000u)
        return 0;
    replay->next = first_tick;
    replay->remaining = tick_count;
    replay->fixed_seconds_bits = fixed_seconds_bits;
    replay->valid = 1;
    return 1;
}

int cup_fixed_replay_step(CupFixedReplay *replay, uint32_t tick, const CupFixedInput *input,
                          CupGameFixedStep step, void *owner)
{
    if (!replay || !replay->valid)
        return 0;
    if (replay->dispatching || !replay->remaining || replay->next != tick || !input || !step ||
        !finite_bits(input->horizontal_bits) || !finite_bits(input->vertical_bits)) {
        replay->valid = 0;
        return 0;
    }
    replay->dispatching = 1;
    /* The callback can perform the actual original FixedUpdate at this tick.
     * A rejected tick is sticky; the callback may have changed game state. */
    int ok = step(owner, tick, replay->fixed_seconds_bits, input);
    replay->dispatching = 0;
    if (!ok || !replay->valid) {
        replay->valid = 0;
        return 0;
    }
    if (--replay->remaining)
        ++replay->next;
    return 1;
}

int cup_fixed_replay_finish(const CupFixedReplay *replay)
{
    return replay && replay->valid && !replay->remaining && !replay->dispatching;
}
