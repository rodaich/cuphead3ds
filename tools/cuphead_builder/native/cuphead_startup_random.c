#include "cuphead_startup_random.h"
#include "cuphead_object_arena.h"

static CupUnityRandomInt engine_draw;
static void *engine_state;
static uint32_t bound_generation;
static unsigned drawing;

int cup_u_bind_startup_random(CupUnityRandomInt draw, void *state)
{
    const uint32_t g = cup_rt_generation();
    if (!g || !draw || drawing || bound_generation == g)
        return 0;
    engine_draw = draw;
    engine_state = state;
    bound_generation = g;
    return 1;
}

static int draw_range(uint32_t min, uint32_t max, uint32_t *out)
{
    const uint32_t g = cup_rt_generation();
    if (!g || g != bound_generation || !engine_draw || !out || drawing)
        return 0;
    uint32_t value = max;
    drawing = 1;
    const int accepted = engine_draw(engine_state,min,max,&value);
    drawing = 0;
    if (accepted != 1 || g != cup_rt_generation() || value >= max)
        return 0;
    *out = value;
    return 1;
}

int cup_u_startup_random_range(uint32_t min,uint32_t max,uint32_t *out)
{
    return min==0u && max==2u && draw_range(min,max,out);
}

int cup_u_playerdata_puzzle_random_range(uint32_t min,uint32_t max,uint32_t *out)
{
    return min==0u && max>=6u && max<=8u && draw_range(min,max,out);
}
