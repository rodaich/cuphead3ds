#include "cuphead_playerdata_dialogue_cache.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"

static unsigned char *dialogue_cache;
static uint32_t initialized_generation;

static int valid_initialized(uint32_t generation)
{
    return generation && generation == initialized_generation;
}

int cup_u_dialogue_cache_publish_empty(unsigned char *empty)
{
    uint32_t current = cup_rt_generation(), size;
    if (!current || valid_initialized(current) ||
        !cup_rt_string_length(empty, &size) || size != 0)
        return 0;
    dialogue_cache = empty;
    initialized_generation = current;
    return 1;
}

int cup_u_dialogue_cache_read(unsigned char **result)
{
    uint32_t size;
    if (!result || !valid_initialized(cup_rt_generation()) ||
        (dialogue_cache && !cup_rt_string_length(dialogue_cache, &size)))
        return 0;
    *result = dialogue_cache;
    return 1;
}

int cup_u_dialogue_cache_store(unsigned char *value)
{
    uint32_t size;
    if (!valid_initialized(cup_rt_generation()) ||
        (value && !cup_rt_string_length(value, &size)))
        return 0;
    dialogue_cache = value;
    return 1;
}
