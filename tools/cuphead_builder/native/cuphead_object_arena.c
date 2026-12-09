#include "cuphead_object_arena.h"

#define ALIGNMENT 8u
#define HEADER_BYTES 8u
static unsigned char *arena;
static uint32_t capacity;
static uint32_t used;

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
