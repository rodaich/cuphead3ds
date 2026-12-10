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
    if (initialized && generation == now) {
        for (unsigned i = 0; i < 32; ++i)
            if (layers[i] != source[i])
                return 0;
        return 1;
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

enum { MAX_PROJECT_TAGS = 1024 };
static const unsigned char *project_tags[MAX_PROJECT_TAGS];
static uint32_t tag_generation, tag_count;
static int tags_initialized;

/* Internal registry write: caller proved membership in current TagManager. */
extern int cup_u_store_verified_owner_tag(const unsigned char *owner, const unsigned char *name);

int cup_u_publish_project_tags(const unsigned char *const names[], uint32_t count)
{
    uint32_t now = cup_rt_generation();
    if (!now || count > MAX_PROJECT_TAGS || (count && !names))
        return 0;
    for (uint32_t i = 0; i < count; ++i) {
        uint32_t length;
        if (!cup_rt_string_length(names[i], &length) || !length)
            return 0;
        for (uint32_t j = 0; j < i; ++j)
            if (names[j] == names[i])
                return 0;
    }
    if (tags_initialized && tag_generation == now) {
        if (tag_count != count)
            return 0;
        for (uint32_t i = 0; i < count; ++i)
            if (project_tags[i] != names[i])
                return 0;
        return 1;
    }
    for (uint32_t i = 0; i < count; ++i)
        project_tags[i] = names[i];
    tag_generation = now;
    tag_count = count;
    tags_initialized = 1;
    return 1;
}

int cup_u_set_gameobject_tag(const unsigned char *owner, const unsigned char *name)
{
    if (!tags_initialized || tag_generation != cup_rt_generation())
        return 0;
    for (uint32_t i = 0; i < tag_count; ++i)
        if (project_tags[i] == name)
            return cup_u_store_verified_owner_tag(owner, name);
    return 0;
}
