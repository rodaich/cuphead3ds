#include "cuphead_player_instantiate.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"

static uint32_t bound_generation;
static unsigned char *sources[3];
static CupPlayerCloneLifecycle provider;
static void *provider_context;
static int running;

static int index_of(uint32_t type)
{
    switch (type) {
    case CUP_PLAYER_GROUND_TYPE: return 0;
    case CUP_PLAYER_PLANE_TYPE: return 1;
    case CUP_PLAYER_ARCADE_TYPE: return 2;
    default: return -1;
    }
}

static int source_asset(unsigned char *prototype, uint32_t type)
{
    uint32_t size;
    return prototype && cup_rt_read_payload_size(prototype,type,&size)
        && !cup_u_is_known_component(prototype,type);
}

int cup_u_bind_player_instantiate(uint32_t generation, CupPlayerCloneLifecycle clone, void *context)
{
    if (running || !generation || generation != cup_rt_generation()
        || generation == bound_generation || !clone)
        return 0;
    for (unsigned i=0;i<3;++i)
        sources[i]=0;
    provider=clone;
    provider_context=context;
    bound_generation=generation;
    return 1;
}

int cup_u_enroll_player_prototype(uint32_t generation, unsigned char *prototype, uint32_t type)
{
    const int i=index_of(type);
    if (running || i<0 || !generation || generation!=bound_generation
        || generation!=cup_rt_generation() || sources[i] || !source_asset(prototype,type))
        return 0;
    sources[i]=prototype;
    return 1;
}

int cup_u_instantiate_player(unsigned char *prototype, uint32_t type, unsigned char **out)
{
    const int i=index_of(type);
    const uint32_t generation=cup_rt_generation();
    if (running || i<0 || !out || !generation || generation!=bound_generation
        || !provider || sources[i]!=prototype || !source_asset(prototype,type))
        return 0;
    uint32_t checkpoint=cup_rt_allocation_checkpoint();
    CupPlayerCloneResult result={0,0,0};
    running=1;
    const int ok=provider(provider_context,prototype,type,generation,&result);
    running=0;
    if (ok!=1 || result.generation!=generation || generation!=cup_rt_generation()
        || result.completed!=CUP_PLAYER_CLONE_COMPLETE || !result.object
        || result.object==prototype || !source_asset(prototype,type)
        || !cup_rt_payload_allocated_after(result.object,type,generation,checkpoint)
        || !cup_u_is_registered_component(result.object,type))
        return 0;
    *out=result.object;
    return 1;
}
