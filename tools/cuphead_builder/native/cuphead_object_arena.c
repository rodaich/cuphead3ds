#include "cuphead_object_arena.h"
#include "cuphead_arena_fresh_internal.h"

#define ALIGNMENT 8u
#define HEADER_BYTES 8u
static unsigned char *arena;
static uint32_t capacity;
static uint32_t used;
static uint32_t generation;
static unsigned batch_in_progress;

static void put_u32(unsigned char *p, uint32_t v)
{
    for (unsigned i = 0; i < 4; ++i)
        p[i] = (unsigned char)(v >> (8u * i));
}

int cup_rt_bind_arena(void *storage, uint32_t bytes)
{
    uintptr_t start = (uintptr_t)storage;
    if (batch_in_progress || generation==UINT32_MAX || !start || (start & (ALIGNMENT - 1u)) || bytes < HEADER_BYTES + ALIGNMENT
        || UINTPTR_MAX - start < bytes)
        return 0;
    arena = storage;
    capacity = bytes;
    used = 0;
    ++generation;
    return 1;
}

int cup_rt_unbind_arena(void *storage,uint32_t expected_generation)
{
    if (batch_in_progress || !arena || arena!=storage ||
        !expected_generation || expected_generation!=generation) return 0;
    arena=0;
    capacity=used=0;
    return 1;
}

static unsigned char *new_payload(uint32_t type_token, uint32_t payload_bytes)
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


unsigned char *cup_rt_new(uint32_t type_token, uint32_t payload_bytes)
{
    return batch_in_progress ? 0 : new_payload(type_token, payload_bytes);
}

int cup_rt_publish_fresh_batch(uint32_t expected_generation,
                              const CupArenaFreshSpec *specs, uint32_t count,
                              CupArenaFreshPublisher publish, void *context)
{
    if (!arena || batch_in_progress || !expected_generation || expected_generation != generation ||
        !specs || !count || count > CUP_ARENA_FRESH_LIMIT || !publish)
        return 0;
    uint32_t remaining = capacity - used;
    for (uint32_t i = 0; i < count; ++i) {
        uint32_t tag = specs[i].tag, size = specs[i].size;
        if (tag <= 0x02000000u || tag > 0x02ffffffu || !size ||
            size > UINT32_MAX - HEADER_BYTES - (ALIGNMENT - 1u))
            return 0;
        uint32_t total = (HEADER_BYTES + size + ALIGNMENT - 1u) & ~(ALIGNMENT - 1u);
        if (total > remaining)
            return 0;
        remaining -= total;
    }

    unsigned char *fresh[count];
    uint32_t start = used;
    batch_in_progress = 1;
    for (uint32_t i = 0; i < count; ++i)
        fresh[i] = new_payload(specs[i].tag, specs[i].size);
    if (!publish(fresh, count, context)) {
        /* The trusted publisher must not have made incomplete wrappers visible. */
        volatile unsigned char *scratch = arena;
        for (uint32_t i = start; i < used; ++i)
            scratch[i] = 0;
        used = start;
        batch_in_progress = 0;
        return 0;
    }
    batch_in_progress = 0;
    return 1;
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
    return arena ? generation : 0;
}

uint32_t cup_rt_allocation_checkpoint(void)
{
    return used;
}

int cup_rt_payload_allocated_after(const unsigned char *object, uint32_t type_token,
                                   uint32_t expected_generation, uint32_t checkpoint)
{
    uint32_t payload_bytes;
    if (!expected_generation || generation != expected_generation || checkpoint > used ||
        !cup_rt_read_payload_size(object,type_token,&payload_bytes))
        return 0;
    return (uintptr_t)object - (uintptr_t)arena - HEADER_BYTES >= checkpoint;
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

int cup_rt_read_payload_size(const unsigned char *object, uint32_t type_token, uint32_t *bytes)
{
    if (!arena || !object || !bytes || type_token <= 0x02000000u || type_token > 0x02ffffffu)
        return 0;
    uintptr_t start = (uintptr_t)arena, ptr = (uintptr_t)object;
    if ((ptr & (ALIGNMENT - 1u)) || ptr < start || ptr - start < HEADER_BYTES
        || ptr - start >= used)
        return 0;

    /* A plausible tag and length before an interior address are not a live
     * allocation. Walk current allocation boundaries from the arena base. */
    uint32_t candidate = (uint32_t)(ptr - start) - HEADER_BYTES;
    for (uint32_t offset = 0; offset <= candidate;) {
        uint32_t remaining = used - offset;
        if (remaining < HEADER_BYTES + ALIGNMENT)
            return 0;
        uint32_t tag = get_u32(arena + offset);
        uint32_t size = get_u32(arena + offset + 4);
        if (tag <= 0x02000000u || tag > 0x02ffffffu || !size || size > remaining - HEADER_BYTES
            || size > UINT32_MAX - HEADER_BYTES - (ALIGNMENT - 1u))
            return 0;
        uint32_t total = (HEADER_BYTES + size + ALIGNMENT - 1u) & ~(ALIGNMENT - 1u);
        if (total > remaining)
            return 0;
        if (offset == candidate) {
            if (tag != type_token)
                return 0;
            *bytes = size;
            return 1;
        }
        offset += total;
    }
    return 0;
}

int cup_rt_matches_payload(const unsigned char *object, uint32_t type_token, uint32_t bytes)
{
    return type_token && cup_rt_typeof(object) == type_token && get_u32(object - 4) == bytes;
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
#define MAPPED_ARRAY_HEADER_BYTES 16u
#define ARRAY_TAG_MASK 0xfff00000u
#define VALUE_ARRAY_TAG 0x02e00000u
#define MAPPED_ARRAY_TAG 0x02d00000u

static unsigned char *new_array(uint32_t type_token, uint32_t count,
                                uint32_t element_bytes, uint32_t header_bytes)
{
    if (count > INT32_MAX || !element_bytes || (element_bytes & 3u) ||
        (uint64_t)count * element_bytes > UINT32_MAX - header_bytes)
        return 0;
    unsigned char *array = cup_rt_new(type_token, header_bytes + count * element_bytes);
    if (array) {
        put_u32(array, count);
        put_u32(array + 4, element_bytes);
    }
    return array;
}

unsigned char *cup_rt_new_array(uint32_t type_token, uint32_t count, uint32_t element_bytes)
{
    if ((type_token & ARRAY_TAG_MASK) != VALUE_ARRAY_TAG)
        return 0;
    return new_array(type_token, count, element_bytes, ARRAY_HEADER_BYTES);
}

unsigned char *cup_rt_new_mapped_array(uint32_t type_token, uint32_t count, uint32_t element_bytes,
                                      uint32_t reference_offset)
{
    if ((type_token & ARRAY_TAG_MASK) != MAPPED_ARRAY_TAG || element_bytes < 4 ||
        (reference_offset & 3u) || reference_offset > element_bytes - 4)
        return 0;
    unsigned char *array = new_array(type_token, count, element_bytes, MAPPED_ARRAY_HEADER_BYTES);
    if (array)
        put_u32(array + 8, reference_offset);
    return array;
}

static unsigned char *array_element(unsigned char *array, uint32_t type_token,
                                    uint32_t index, uint32_t header_bytes)
{
    if (cup_rt_typeof(array) != type_token)
        return 0;
    uint32_t size = get_u32(array - 4);
    if (size < header_bytes)
        return 0;
    uint32_t count = get_u32(array), width = get_u32(array + 4);
    if (index >= count || !width || (width & 3u) ||
        (uint64_t)count * width != size - header_bytes)
        return 0;
    return array + header_bytes + index * width;
}

unsigned char *cup_rt_array_element(unsigned char *array, uint32_t type_token, uint32_t index)
{
    switch (type_token & ARRAY_TAG_MASK) {
    case VALUE_ARRAY_TAG: return array_element(array, type_token, index, ARRAY_HEADER_BYTES);
    case MAPPED_ARRAY_TAG: return array_element(array, type_token, index, MAPPED_ARRAY_HEADER_BYTES);
    default: return 0;
    }
}

unsigned char *cup_rt_array_reference_slot(unsigned char *array, uint32_t type_token, uint32_t index)
{
    if ((type_token & ARRAY_TAG_MASK) != MAPPED_ARRAY_TAG)
        return 0;
    unsigned char *element = array_element(array, type_token, index, MAPPED_ARRAY_HEADER_BYTES);
    if (!element)
        return 0;
    uint32_t offset = get_u32(array + 8), width = get_u32(array + 4);
    return width >= 4 && !(offset & 3u) && offset <= width - 4 ? element + offset : 0;
}


unsigned char *cup_rt_checked_mapped_element(unsigned char *array, uint32_t type_token,
    uint32_t index, uint32_t stride, uint32_t reference_offset)
{
    if ((type_token & ARRAY_TAG_MASK) != MAPPED_ARRAY_TAG || stride < 4 ||
        (reference_offset & 3u) || reference_offset > stride - 4)
        return 0;
    unsigned char *element = array_element(array, type_token, index, MAPPED_ARRAY_HEADER_BYTES);
    if (!element || get_u32(array + 4) != stride || get_u32(array + 8) != reference_offset)
        return 0;
    return element;
}

int cup_rt_read_mapped_array_count(const unsigned char *array, uint32_t type_token,
    uint32_t stride, uint32_t reference_offset, uint32_t *count)
{
    if (!count || (type_token & ARRAY_TAG_MASK)!=MAPPED_ARRAY_TAG ||
        cup_rt_typeof(array)!=type_token || stride<4 || (stride&3u) ||
        (reference_offset&3u) || reference_offset>stride-4)
        return 0;
    uint32_t size=get_u32(array-4);
    if (size<MAPPED_ARRAY_HEADER_BYTES)
        return 0;
    uint32_t n=get_u32(array);
    if (n>INT32_MAX || get_u32(array+4)!=stride || get_u32(array+8)!=reference_offset ||
        (uint64_t)n*stride!=size-MAPPED_ARRAY_HEADER_BYTES)
        return 0;
    *count=n;
    return 1;
}
