#include "cuphead_unity_layers.h"
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"

static const unsigned char *layers[32];
static uint32_t generation;
static int initialized;

int cup_u_publish_layer_names(const unsigned char *const source[32])
{
    uint32_t now = cup_rt_generation();
    if (!source || !now)
        return 0;
    for (unsigned i = 0; i < 32; ++i) {
        if (!source[i])
            continue;
        uint32_t size;
        if (!cup_rt_string_length(source[i], &size) || !size)
            return 0;
        for (unsigned j = 0; j < i; ++j)
            if (source[j] == source[i])
                return 0;
    }
    for (unsigned i = 0; i < 32; ++i)
        layers[i] = source[i];
    generation = now;
    initialized = 1;
    return 1;
}

int cup_u_name_to_layer(const unsigned char *name, uint32_t *layer)
{
    uint32_t size;
    if (!layer || !initialized || generation != cup_rt_generation()
        || !cup_rt_string_length(name, &size))
        return 0;
    for (unsigned i = 0; i < 32; ++i)
        if (layers[i] == name) {
            *layer = i;
            return 1;
        }
    *layer = UINT32_MAX;
    return 1;
}
