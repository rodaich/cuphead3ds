#include "cuphead_rewired_axes.h"
#include "cuphead_object_arena.h"

static int live(const CupReplayAxes *axes)
{
    return axes && axes->receiver && cup_rt_generation() == axes->generation &&
           cup_rt_typeof(axes->receiver) == axes->tag;
}

int cup_replay_axes_bind(CupReplayAxes *axes, const unsigned char *receiver, uint32_t type_tag)
{
    if (!axes || !receiver || !type_tag || cup_rt_typeof(receiver) != type_tag)
        return 0;
    if (axes->active) {
        axes->fault = 1;
        return 0;
    }
    *axes = (CupReplayAxes){.receiver = receiver, .tag = type_tag, .generation = cup_rt_generation()};
    return 1;
}

int cup_replay_axes_get(CupReplayAxes *axes, const unsigned char *receiver, uint32_t tick,
                        uint32_t action, uint32_t *out)
{
    if (!axes || !axes->active)
        return 0;
    if (axes->fault || !out || receiver != axes->receiver || tick != axes->active_tick ||
        action >= 2 || !live(axes)) {
        axes->fault = 1;
        return 0;
    }
    *out = axes->bits[action];
    return 1;
}

typedef struct { CupReplayAxes *axes; CupAxisGameStep body; void *owner; } AxisStep;

static int dispatch(void *context, uint32_t tick, uint32_t fixed_bits, const CupFixedInput *input)
{
    AxisStep *call = context;
    CupReplayAxes *axes = call->axes;
    if (!live(axes) || axes->active)
        return 0;
    axes->active_tick = tick;
    axes->bits[0] = input->horizontal_bits;
    axes->bits[1] = input->vertical_bits;
    axes->fault = 0;
    axes->active = 1;
    int ok = call->body(call->owner, axes, tick, fixed_bits, input);
    ok = ok && !axes->fault && live(axes);
    axes->active = 0;
    axes->fault = 0;
    axes->active_tick = 0;
    axes->bits[0] = axes->bits[1] = 0;
    return ok;
}

int cup_replay_axes_step(CupReplayAxes *axes, CupFixedReplay *replay, uint32_t tick,
                         const CupFixedInput *input, CupAxisGameStep body, void *owner)
{
    if (axes && axes->active) {
        axes->fault = 1;
        return 0;
    }
    if (!live(axes) || !body)
        return 0;
    AxisStep call = {axes, body, owner};
    return cup_fixed_replay_step(replay, tick, input, dispatch, &call);
}
