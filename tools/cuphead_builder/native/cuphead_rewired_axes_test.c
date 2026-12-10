#include "cuphead_rewired_axes.h"
#include "cuphead_object_arena.h"
#include <assert.h>
#include <stddef.h>

enum { REWIRED_FIXTURE = 0x02000c00u, DIFFERENT_TYPE = 0x02000c01u, STEP = 0x3c88888au };

typedef struct {
    unsigned char *receiver, *foreign;
    CupFixedReplay *replay;
    int fault_case;
} Fixture;

static int simulate(void *context, CupReplayAxes *axes, uint32_t tick,
                    uint32_t fixed_bits, const CupFixedInput *input)
{
    Fixture *fixture = context;
    uint32_t value = 13;
    assert(fixed_bits == STEP);
    assert(cup_replay_axes_get(axes, fixture->receiver, tick, 0, &value) && value == input->horizontal_bits);
    assert(cup_replay_axes_get(axes, fixture->receiver, tick, 1, &value) && value == input->vertical_bits);
    value = 17;
    if (fixture->fault_case == 1)
        assert(!cup_replay_axes_get(axes, fixture->foreign, tick, 0, &value));
    if (fixture->fault_case == 2)
        assert(!cup_replay_axes_get(axes, fixture->receiver, tick + 1, 0, &value));
    if (fixture->fault_case == 3)
        assert(!cup_replay_axes_get(axes, fixture->receiver, tick, 2, &value));
    if (fixture->fault_case == 4)
        assert(!cup_replay_axes_step(axes, fixture->replay, tick, input, simulate, fixture));
    assert(value == 17);
    return 1; /* A bad adapter access fails the replay even if caller ignores it. */
}

int main(void)
{
    uint32_t storage[64];
    assert(cup_rt_bind_arena(storage, sizeof storage));
    unsigned char *p1 = cup_rt_new(REWIRED_FIXTURE, 4);
    unsigned char *p2 = cup_rt_new(REWIRED_FIXTURE, 4);
    assert(p1 && p2 && p1 != p2);
    CupReplayAxes axes = {0};
    uint32_t value = 29;
    assert(!cup_replay_axes_bind(&axes, p1, DIFFERENT_TYPE));
    assert(cup_replay_axes_bind(&axes, p1, REWIRED_FIXTURE));
    assert(!cup_replay_axes_get(&axes, p1, 10, 0, &value) && value == 29);

    CupFixedReplay replay = {0};
    Fixture fixture = {p1, p2, &replay, 0};
    CupFixedInput sample = {.horizontal_bits = 0x80000000u, .vertical_bits = 1u};
    assert(cup_fixed_replay_init(&replay, 10, 2, STEP));
    assert(cup_replay_axes_step(&axes, &replay, 10, &sample, simulate, &fixture));
    sample.horizontal_bits = 0x3ea00000u;
    sample.vertical_bits = 0xbf000000u;
    assert(cup_replay_axes_step(&axes, &replay, 11, &sample, simulate, &fixture));
    assert(cup_fixed_replay_finish(&replay));
    assert(!cup_replay_axes_get(&axes, p1, 11, 1, &value) && value == 29);

    for (int i = 1; i <= 4; ++i) {
        fixture.fault_case = i;
        assert(cup_fixed_replay_init(&replay, 10, 1, STEP));
        assert(!cup_replay_axes_step(&axes, &replay, 10, &sample, simulate, &fixture));
        assert(!cup_fixed_replay_finish(&replay));
    }

    assert(cup_rt_bind_arena(storage, sizeof storage));
    assert(cup_rt_new(REWIRED_FIXTURE, 4) == p1);
    assert(cup_fixed_replay_init(&replay, 10, 1, STEP));
    assert(!cup_replay_axes_step(&axes, &replay, 10, &sample, simulate, &fixture));
    return 0;
}
