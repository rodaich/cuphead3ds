#include "cuphead_first_awake.h"
#include "cuphead_object_arena.h"

static uint32_t requested_generation;

int cup_u_first_awake_request_frame_rate(uint32_t rate)
{
    uint32_t generation=cup_rt_generation();
    if (rate!=60u || !generation) return 0;
    requested_generation=generation;
    return 1;
}

int cup_u_first_awake_read_frame_rate(uint32_t *rate)
{
    if (!rate || !requested_generation || requested_generation!=cup_rt_generation()) return 0;
    *rate=60u;
    return 1;
}
