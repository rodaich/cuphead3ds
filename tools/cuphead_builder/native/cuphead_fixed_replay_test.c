#include "cuphead_fixed_replay.h"

#define CHECK(test) do { if (!(test)) return __LINE__; } while (0)
#define DT_20MS 0x3ca3d70au
typedef struct {
    uint32_t tick, calls;
    int reject;
    CupFixedInput previous;
} Walk;

static int game_step(void *owner, uint32_t tick, uint32_t fixed_bits, const CupFixedInput *input)
{
    Walk *walk = owner;
    if (tick != walk->tick || fixed_bits != DT_20MS)
        return 0;
    ++walk->calls;
    ++walk->tick;
    walk->previous = *input;
    return !walk->reject;
}

int main(void)
{
    CupFixedReplay replay;
    CupFixedInput input = {7, 4, 0, 0x3f800000u, 0x80000000u};
    Walk walk = {23, 0, 0, {0, 0, 0, 0, 0}};
    CHECK(cup_fixed_replay_init(&replay, 23, 2, DT_20MS));
    CHECK(!cup_fixed_replay_finish(&replay));
    CHECK(cup_fixed_replay_step(&replay, 23, &input, game_step, &walk));
    CHECK(walk.previous.down == 4 && walk.previous.vertical_bits == 0x80000000u);
    input.down = 0; input.up = 1; input.held = 6;
    CHECK(cup_fixed_replay_step(&replay, 24, &input, game_step, &walk));
    CHECK(cup_fixed_replay_finish(&replay) && walk.calls == 2 && walk.previous.up == 1);
    CHECK(!cup_fixed_replay_step(&replay, 25, &input, game_step, &walk) && walk.calls == 2);
    CHECK(cup_fixed_replay_init(&replay, 23, 2, DT_20MS));
    CHECK(!cup_fixed_replay_step(&replay, 24, &input, game_step, &walk));
    CHECK(!cup_fixed_replay_step(&replay, 23, &input, game_step, &walk));
    CHECK(cup_fixed_replay_init(&replay, 25, 1, DT_20MS));
    walk.reject = 1;
    CHECK(!cup_fixed_replay_step(&replay, 25, &input, game_step, &walk) && walk.calls == 3);
    CHECK(!cup_fixed_replay_finish(&replay));
    CHECK(!cup_fixed_replay_init(&replay, UINT32_MAX, 2, DT_20MS));
    CHECK(!cup_fixed_replay_init(&replay, 0, 1, 0x7f800000u));
    CHECK(cup_fixed_replay_init(&replay, UINT32_MAX, 1, DT_20MS));
    walk.tick = UINT32_MAX; walk.reject = 0;
    CHECK(cup_fixed_replay_step(&replay, UINT32_MAX, &input, game_step, &walk));
    CHECK(cup_fixed_replay_finish(&replay));
    return 0;
}
