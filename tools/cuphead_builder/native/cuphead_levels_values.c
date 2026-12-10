#include "cuphead_levels_values.h"
#include "cuphead_object_arena.h"

unsigned char *cup_levels_clone_bound(void)
{
    /* Preserve original alias multiplicity and unsigned bit ordering. */
    for (uint32_t i = 1; i < CUP_LEVELS_ARRAY_COUNT; ++i) {
        if (cup_levels_verified_source[i - 1] > cup_levels_verified_source[i])
            return 0;
    }
    unsigned char *a = cup_rt_new_array(CUP_LEVELS_ARRAY_TAG, CUP_LEVELS_ARRAY_COUNT, 4);
    if (!a)
        return 0;
    for (uint32_t i = 0; i < CUP_LEVELS_ARRAY_COUNT; ++i) {
        unsigned char *slot = cup_rt_array_element(a, CUP_LEVELS_ARRAY_TAG, i);
        if (!slot)
            return 0;
        uint32_t bits = cup_levels_verified_source[i];
        for (unsigned j = 0; j < 4; ++j)
            slot[j] = (unsigned char)(bits >> (8 * j));
    }
    return a;
}
