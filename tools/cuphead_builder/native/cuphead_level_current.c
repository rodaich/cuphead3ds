#include "cuphead_level_current.h"
#include "cuphead_component_cast.h"
#include "cuphead_object_arena.h"

static unsigned char *current;
static uint32_t current_generation;

int cup_u_begin_level_current(uint32_t generation)
{
    if (!generation || generation != cup_rt_generation() || generation == current_generation)
        return 0;
    current = 0;
    current_generation = generation;
    return 1;
}

int cup_u_write_level_current(unsigned char *value, int (*accept_level)(uint32_t))
{
    if (!current_generation || current_generation != cup_rt_generation())
        return 0;
    return cup_u_checked_component_cast(value,accept_level,&current);
}

int cup_u_read_level_current(int (*accept_level)(uint32_t), unsigned char **out)
{
    if (!current_generation || current_generation != cup_rt_generation())
        return 0;
    return cup_u_checked_component_cast(current,accept_level,out);
}
