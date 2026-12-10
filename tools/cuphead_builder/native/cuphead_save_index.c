#include "cuphead_save_index.h"
#include "cuphead_object_arena.h"

static uint32_t generation;
static cup_u_playerdata_static_reader read_static;
static void *context;

int cup_u_bind_playerdata_statics(uint32_t gen, cup_u_playerdata_static_reader read, void *ctx)
{
    if (!gen || gen != cup_rt_generation() || gen == generation || !read)
        return 0;
    generation = gen;
    read_static = read;
    context = ctx;
    return 1;
}

int cup_u_read_playerdata_static(uint32_t slot, uint32_t *out)
{
    const uint32_t called_generation = generation;
    uint32_t value = 0;
    if (!out || slot > CUP_SAVE_KEY_ARRAY_LENGTH || !generation ||
        generation != cup_rt_generation() || !read_static ||
        read_static(context, (enum cup_u_playerdata_save_slot)slot, &value) != 1 ||
        called_generation != cup_rt_generation() ||
        (slot == CUP_SAVE_KEY_ARRAY_LENGTH && value != 3u))
        return 0;
    *out = value;
    return 1;
}
