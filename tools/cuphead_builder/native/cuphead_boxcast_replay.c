#include <stdint.h>
#include "cuphead_boxcast_replay.h"
#include "cuphead_object_arena.h"

enum { HIT_CAPACITY = 25, HIT_STRIDE = 36, COLLIDER_OFFSET = 32 };

static int finite_bits(uint32_t value)
{
    return (value & 0x7f800000u) != 0x7f800000u;
}

static int same_query(const CupBoxCastQuery *a, const CupBoxCastQuery *b)
{
    if (!a || a->layer_mask != b->layer_mask)
        return 0;
    for (unsigned i = 0; i < 8; ++i)
        if ((!finite_bits(a->words[i]) && !(i == 7 && a->words[i] == 0x7f800000u)) || a->words[i] != b->words[i])
            return 0;
    return 1;
}

int cup_boxcast_replay_init(CupBoxCastReplay *r, uint32_t tick,
                            const CupOriginalBoxCast *casts, uint32_t count)
{
    if (!r)
        return 0;
    r->valid = 0;
    uint32_t generation = cup_rt_generation();
    if ((count && !casts) || count > 256 || !generation)
        return 0;
    r->casts = casts;
    r->tick = tick;
    r->count = count;
    r->consumed = 0;
    r->arena_generation = generation;
    r->valid = 1;
    return 1;
}

int cup_boxcast_replay_read(CupBoxCastReplay *r, uint32_t tick, const CupBoxCastQuery *query,
                            unsigned char *array, uint32_t array_tag, uint32_t *out)
{
    if (!r || !r->valid)
        return 0;
    r->valid = 0;
    if (r->tick != tick || r->arena_generation != cup_rt_generation()
        || r->consumed >= r->count || !out)
        return 0;
    const CupOriginalBoxCast *cast = &r->casts[r->consumed];
    if (!same_query(query, &cast->query) || cast->count > HIT_CAPACITY || (cast->count && !cast->hits))
        return 0;

    unsigned char *first = cup_rt_array_element(array, array_tag, 0);
    unsigned char *last = cup_rt_array_element(array, array_tag, HIT_CAPACITY - 1);
    if (!first || !last || (uintptr_t)last - (uintptr_t)first != (HIT_CAPACITY - 1) * HIT_STRIDE
        || cup_rt_array_element(array, array_tag, HIT_CAPACITY)
        || cup_rt_array_reference_slot(array, array_tag, 0) != first + COLLIDER_OFFSET)
        return 0;
    for (uint32_t i = 0; i < cast->count; ++i) {
        const CupBoxCastHit *hit = &cast->hits[i];
        if (!hit->collider || !hit->collider_tag || (uintptr_t)hit->collider > UINT32_MAX
            || cup_rt_typeof(hit->collider) != hit->collider_tag)
            return 0;
        for (unsigned w = 0; w < 8; ++w)
            if (!finite_bits(hit->words[w]))
                return 0;
    }

    for (uint32_t i = 0; i < cast->count; ++i) {
        unsigned char *element = first + i * HIT_STRIDE;
        const CupBoxCastHit *hit = &cast->hits[i];
        for (unsigned w = 0; w < 8; ++w)
            for (unsigned b = 0; b < 4; ++b)
                element[w * 4 + b] = (unsigned char)(hit->words[w] >> (8 * b));
        if (!cup_rt_store_ref(element + COLLIDER_OFFSET, hit->collider, hit->collider_tag))
            __builtin_trap(); /* Preflight and same-generation, single-threaded arena proved this store. */
    }
    *out = cast->count;
    ++r->consumed;
    r->valid = 1;
    return 1;
}

int cup_boxcast_replay_finish(const CupBoxCastReplay *r)
{
    return r && r->valid && r->consumed == r->count && r->arena_generation == cup_rt_generation();
}
