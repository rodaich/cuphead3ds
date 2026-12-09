#include "cuphead_object_arena.h"

#define ALIGNMENT 8u
#define HEADER_BYTES 8u
static unsigned char *arena;
static uint32_t capacity;
static uint32_t used;
static uint32_t generation;

static void put_u32(unsigned char *p, uint32_t v)
{
    for (unsigned i = 0; i < 4; ++i)
        p[i] = (unsigned char)(v >> (8u * i));
}

int cup_rt_bind_arena(void *storage, uint32_t bytes)
{
    uintptr_t start = (uintptr_t)storage;
    if (!start || (start & (ALIGNMENT - 1u)) || bytes < HEADER_BYTES + ALIGNMENT
        || UINTPTR_MAX - start < bytes)
        return 0;
    arena = storage;
    capacity = bytes;
    used = 0;
    ++generation;
    return 1;
}

unsigned char *cup_rt_new(uint32_t type_token, uint32_t payload_bytes)
{
    if (!arena || type_token <= 0x02000000u || type_token > 0x02ffffffu
        || payload_bytes == 0 || payload_bytes > UINT32_MAX - HEADER_BYTES - (ALIGNMENT - 1u))
        return 0;
    uint32_t total = (HEADER_BYTES + payload_bytes + (ALIGNMENT - 1u)) & ~(ALIGNMENT - 1u);
    if (total > capacity - used)
        return 0;
    unsigned char *object = arena + used;
    used += total;
    put_u32(object, type_token);
    put_u32(object + 4, payload_bytes);
    /* Volatile byte stores avoid a libc memset dependency under -ffreestanding. */
    volatile unsigned char *payload = object + HEADER_BYTES;
    for (uint32_t i = 0; i < total - HEADER_BYTES; ++i)
        payload[i] = 0;
    return object + HEADER_BYTES;
}

static uint32_t get_u32(const unsigned char *p)
{
    uint32_t value = 0;
    for (unsigned i = 0; i < 4; ++i)
        value |= (uint32_t)p[i] << (8u * i);
    return value;
}

uint32_t cup_rt_generation(void)
{
    return generation;
}

uint32_t cup_rt_typeof(const unsigned char *object)
{
    if (!arena || !object)
        return 0;
    uintptr_t start = (uintptr_t)arena;
    uintptr_t ptr = (uintptr_t)object;
    if ((ptr & (ALIGNMENT - 1u)) || ptr < start || ptr - start < HEADER_BYTES
        || ptr - start >= used)
        return 0;
    const unsigned char *header = arena + (ptr - start - HEADER_BYTES);
    uint32_t token = get_u32(header);
    uint32_t size = get_u32(header + 4);
    if (token <= 0x02000000u || token > 0x02ffffffu || !size || size > used - (ptr - start))
        return 0;
    return token;
}

int cup_rt_store_ref(unsigned char *slot, unsigned char *object, uint32_t type_token)
{
    if (!slot || ((uintptr_t)slot & 3u) || !arena
        || type_token <= 0x02000000u || type_token > 0x02ffffffu)
        return 0;
    if (object && ((uintptr_t)object > UINT32_MAX || cup_rt_typeof(object) != type_token))
        return 0;
    put_u32(slot, (uint32_t)(uintptr_t)object);
    return 1;
}

#define ARRAY_HEADER_BYTES 8u

unsigned char *cup_rt_new_array(uint32_t type_token, uint32_t count, uint32_t element_bytes)
{
    // The high bit denotes a negative managed int32 array length.
    if ((type_token & 0xfff00000u) != 0x02e00000u || count > INT32_MAX ||
        !element_bytes || (element_bytes & 3u) ||
        (uint64_t)count * element_bytes > UINT32_MAX - ARRAY_HEADER_BYTES)
        return 0;
    unsigned char *array = cup_rt_new(type_token, ARRAY_HEADER_BYTES + count * element_bytes);
    if (array) {
        put_u32(array, count);
        put_u32(array + 4, element_bytes);
    }
    return array;
}

unsigned char *cup_rt_array_element(unsigned char *array, uint32_t type_token, uint32_t index)
{
    if ((type_token & 0xfff00000u) != 0x02e00000u || cup_rt_typeof(array) != type_token)
        return 0;
    uint32_t size = get_u32(array - 4);
    if (size < ARRAY_HEADER_BYTES)
        return 0;
    uint32_t count = get_u32(array), width = get_u32(array + 4);
    if (index >= count || !width || (width & 3u) ||
        (uint64_t)count * width != size - ARRAY_HEADER_BYTES)
        return 0;
    return array + ARRAY_HEADER_BYTES + index * width;
}
