#include "cuphead_cli_byte_array.h"
#include "cuphead_object_arena.h"

#define COUNT_BYTES 4u

static int byte_array_tag(uint32_t tag)
{
    return (tag & 0xfff00000u) == CUP_RT_CLI_BYTE_ARRAY_TAG_BASE;
}

unsigned char *cup_rt_new_cli_byte_array(uint32_t tag, uint32_t count)
{
    if (!byte_array_tag(tag) || count > INT32_MAX)
        return 0;
    unsigned char *array = cup_rt_new(tag, COUNT_BYTES + count);
    if (array)
        for (unsigned i = 0; i < COUNT_BYTES; ++i)
            array[i] = (unsigned char)(count >> (8u * i));
    return array;
}

static int checked_index(const unsigned char *array, uint32_t tag, uint32_t index)
{
    uint32_t payload;
    if (!byte_array_tag(tag) || !cup_rt_read_payload_size(array, tag, &payload)
        || payload < COUNT_BYTES)
        return 0;
    uint32_t count = 0;
    for (unsigned i = 0; i < COUNT_BYTES; ++i)
        count |= (uint32_t)array[i] << (8u * i);
    return count <= INT32_MAX && index < count && payload == COUNT_BYTES + count
        && cup_rt_matches_payload(array, tag, COUNT_BYTES + count);
}

int cup_rt_load_cli_byte_element(const unsigned char *array, uint32_t tag,
                                 uint32_t index, uint32_t *word)
{
    if (!word || !checked_index(array, tag, index))
        return 0;
    *word = array[COUNT_BYTES + index];
    return 1;
}

int cup_rt_store_cli_byte_element(unsigned char *array, uint32_t tag,
                                  uint32_t index, uint32_t word)
{
    if (!checked_index(array, tag, index))
        return 0;
    array[COUNT_BYTES + index] = (unsigned char)word;
    return 1;
}
