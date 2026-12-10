#include "cuphead_transform_list_growth.h"
#include "cuphead_object_arena.h"
#include "cuphead_transform_list.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
#include <stddef.h>

typedef struct {
    const unsigned char *owner;
    uint32_t generation, capacity;
    unsigned char *slots[];
} Backing;

typedef struct {
    uint32_t generation;
    CupTransformGrowthState state;
    Backing *backing;
} List;

static uint32_t backing_size(uint32_t capacity)
{
    if (!capacity || capacity > INT32_MAX || capacity > (UINT32_MAX - sizeof(Backing)) / sizeof(unsigned char *))
        return 0;
    return (uint32_t)(sizeof(Backing) + (size_t)capacity * sizeof(unsigned char *));
}

static int known_transform(const unsigned char *value)
{
    return !value || cup_u_is_known_component(value, CUP_NATIVE_TRANSFORM);
}

static const List *checked_list(const unsigned char *object)
{
    uint32_t payload;
    if (!cup_rt_read_payload_size(object, CUP_NATIVE_GROWING_TRANSFORM_LIST, &payload)
        || payload != sizeof(List))
        return 0;
    const List *list = (const List *)object;
    if (!list->generation || list->generation != cup_rt_generation()
        || list->state.size > list->state.capacity || list->state.capacity > INT32_MAX)
        return 0;
    if (!list->state.capacity)
        return list->backing ? 0 : list;
    const Backing *backing = list->backing;
    const uint32_t expected = backing_size(list->state.capacity);
    if (!expected || !cup_rt_read_payload_size((const unsigned char *)backing,
                                               CUP_NATIVE_GROWING_TRANSFORM_STORAGE, &payload)
        || payload != expected || backing->owner != object || backing->generation != list->generation
        || backing->capacity != list->state.capacity)
        return 0;
    return list;
}

unsigned char *cup_transform_growth_create(void)
{
    uint32_t generation = cup_rt_generation();
    if (!generation)
        return 0;
    unsigned char *object = cup_rt_new(CUP_NATIVE_GROWING_TRANSFORM_LIST, (uint32_t)sizeof(List));
    if (object)
        ((List *)object)->generation = generation;
    return object;
}

static uint32_t next_capacity(uint32_t capacity, uint32_t required)
{
    /* Original Mono multiplies as unchecked signed Int32. Use defined
     * unsigned arithmetic and compare the result as a signed quantity. */
    uint32_t doubled = capacity * 2u;
    uint32_t next = doubled > INT32_MAX || doubled < 4u ? 4u : doubled;
    return next < required ? required : next;
}

int cup_transform_growth_add(unsigned char *object, unsigned char *value)
{
    if (!checked_list(object) || !known_transform(value))
        return 0;
    List *list = (List *)object;
    if (list->state.size == INT32_MAX)
        return 0;
    uint32_t required = list->state.size + 1u;
    if (required > list->state.capacity) {
        uint32_t capacity = next_capacity(list->state.capacity, required);
        uint32_t bytes = backing_size(capacity);
        if (!bytes)
            return 0;
        Backing *next = (Backing *)cup_rt_new(CUP_NATIVE_GROWING_TRANSFORM_STORAGE, bytes);
        if (!next)
            return 0;
        next->owner = object;
        next->generation = list->generation;
        next->capacity = capacity;
        for (uint32_t i = 0; i < list->state.size; ++i)
            next->slots[i] = list->backing->slots[i];
        next->slots[list->state.size] = value;
        list->backing = next;
        list->state.capacity = capacity;
    } else {
        list->backing->slots[list->state.size] = value;
    }
    list->state.size = required;
    ++list->state.version;
    return 1;
}

int cup_transform_growth_contains(const unsigned char *object, unsigned char *query, uint32_t *found)
{
    const List *list = checked_list(object);
    if (!list || !found || !known_transform(query))
        return 0;
    for (uint32_t i = 0; i < list->state.size; ++i) {
        unsigned char *stored = list->backing->slots[i];
        uint32_t equal;
        if (!known_transform(stored) || !cup_transform_default_equals(stored, query, &equal))
            return 0;
        if (equal) {
            *found = 1;
            return 1;
        }
    }
    *found = 0;
    return 1;
}

int cup_transform_growth_get(const unsigned char *object, uint32_t index, unsigned char **value)
{
    const List *list = checked_list(object);
    if (!list || !value || index >= list->state.size)
        return 0;
    unsigned char *ref = list->backing->slots[index];
    if (!known_transform(ref))
        return 0;
    *value = ref;
    return 1;
}

int cup_transform_growth_read_state(const unsigned char *object, CupTransformGrowthState *state)
{
    const List *list = checked_list(object);
    if (!list || !state)
        return 0;
    *state = list->state;
    return 1;
}
