#include "cuphead_player_mode.h"
#include "cuphead_object_arena.h"

static uint32_t multiplayer_generation;
static uint32_t multiplayer;

int cup_rt_player_multiplayer_write(uint32_t generation, uint32_t value)
{
    if (!generation || generation != cup_rt_generation() || value > 1)
        return 0;
    multiplayer = value;
    multiplayer_generation = generation;
    return 1;
}

int cup_rt_player_multiplayer_read(uint32_t *value)
{
    if (!value || !multiplayer_generation || multiplayer_generation != cup_rt_generation())
        return 0;
    *value = multiplayer;
    return 1;
}
