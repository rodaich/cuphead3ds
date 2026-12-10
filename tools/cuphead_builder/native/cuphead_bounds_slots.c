#include "cuphead_bounds_slots.h"
#include "cuphead_object_arena.h"

enum { SIDE_COUNT = 4, INDEX_BASE = 4 };
#define BOX_COLLIDER_TAG UINT32_C(0x02fffffc)

static unsigned char *base_slot(const unsigned char *slots, uint32_t side)
{
    if (side >= SIDE_COUNT || !cup_rt_matches_payload(slots, CUP_BOUNDS_SLOTS_TAG, INDEX_BASE + SIDE_COUNT * 4))
        return 0;
    return (unsigned char *)slots + INDEX_BASE + side * 4;
}

unsigned char *cup_rt_new_bounds_slots(void)
{
    return cup_rt_new(CUP_BOUNDS_SLOTS_TAG, INDEX_BASE + SIDE_COUNT * 4);
}

int cup_rt_bounds_slots_add(unsigned char *slots, uint32_t side, unsigned char *box)
{
    unsigned char *slot = base_slot(slots, side);
    if (!slot || (slots[0] & (1u << side)))
        return 0;
    if (!cup_rt_store_ref(slot, box, BOX_COLLIDER_TAG))
        return 0;
    slots[0] = (unsigned char)(slots[0] | (1u << side));
    return 1;
}

int cup_rt_bounds_slots_contains(const unsigned char *slots, uint32_t side, uint32_t *out)
{
    if (!out || !base_slot(slots, side))
        return 0;
    *out = (slots[0] >> side) & 1u;
    return 1;
}

int cup_rt_bounds_slots_get(const unsigned char *slots, uint32_t side, unsigned char **out)
{
    const unsigned char *slot = base_slot(slots, side);
    if (!out || !slot || !(slots[0] & (1u << side)))
        return 0;
    uint32_t value = (uint32_t)slot[0] | (uint32_t)slot[1] << 8
                   | (uint32_t)slot[2] << 16 | (uint32_t)slot[3] << 24;
    *out = (unsigned char *)(uintptr_t)value;
    return 1;
}
