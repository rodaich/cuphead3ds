#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"

enum { SLOTS = 4096, MAX_UNITS = 65535, FRESH_SLOTS = 2048 };
typedef struct { unsigned char *string; uint32_t hash; } StringSlot;
static StringSlot table[SLOTS];
static uint16_t occupied_indices[SLOTS];
static unsigned occupied;
static uint32_t generation;
static unsigned char *fresh_strings[FRESH_SLOTS];
static unsigned fresh_count;

static uint32_t read_count(const unsigned char *p)
{
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

static void write_count(unsigned char *p, uint32_t count)
{
    for (unsigned b = 0; b < 4; ++b)
        p[b] = (unsigned char)(count >> (8 * b));
}

static void sync_arena(void)
{
    uint32_t current = cup_rt_generation();
    if (current == generation)
        return;
    /* Volatile prevents a freestanding compiler from inserting memset. */
    volatile StringSlot *clearing = table;
    for (unsigned i = 0; i < occupied; ++i)
        clearing[occupied_indices[i]].string = 0;
    occupied = 0;
    fresh_count = 0;
    generation = current;
}

static uint16_t load_unit(const unsigned char *obj, uint32_t i)
{
    return (uint16_t)((uint16_t)obj[4 + i * 2] | (uint16_t)obj[5 + i * 2] << 8);
}

int cup_rt_string_length(const unsigned char *obj, uint32_t *count)
{
    if (!count || cup_rt_typeof(obj) != CUP_MANAGED_STRING_TAG)
        return 0;
    /* Do not accept arbitrary caller-created payloads with the reserved tag. */
    sync_arena();
    /* Serialized allocations are distinct and recorded in arena address
     * order. Do not intern duplicate text or trust a raw reserved tag. */
    uintptr_t address=(uintptr_t)obj;
    unsigned low=0,high=fresh_count;
    while (low<high) {
        unsigned mid=low+(high-low)/2u;
        if ((uintptr_t)fresh_strings[mid]<address) low=mid+1u;
        else high=mid;
    }
    if (low<fresh_count && fresh_strings[low]==obj) {
        *count=read_count(obj);
        return 1;
    }
    for (unsigned i = 0; i < occupied; ++i)
        if (table[occupied_indices[i]].string == obj) {
            *count = read_count(obj);
            return 1;
        }
    return 0;
}

int cup_rt_string_is_null_or_empty(const unsigned char *obj, uint32_t *result)
{
    uint32_t count;
    if (!result || (obj && !cup_rt_string_length(obj, &count)))
        return 0;
    *result = !obj || count == 0;
    return 1;
}

int cup_rt_string_char_at(const unsigned char *obj, uint32_t index, uint16_t *unit)
{
    uint32_t count;
    if (!unit || !cup_rt_string_length(obj, &count) || index >= count)
        return 0;
    *unit = load_unit(obj, index);
    return 1;
}

int cup_rt_copy_string_units(const unsigned char *string,uint16_t *units,uint32_t count)
{
    uint32_t actual;
    if ((count && !units) || !cup_rt_string_length(string,&actual) || actual!=count)
        return 0;
    for (uint32_t i=0;i<count;++i)
        units[i]=load_unit(string,i);
    return 1;
}

uint32_t cup_rt_serialized_string_slots(void)
{
    sync_arena();
    return generation ? FRESH_SLOTS-fresh_count : 0;
}

unsigned char *cup_rt_new_serialized_string(const uint16_t *units,uint32_t count)
{
    sync_arena();
    if (!generation || (count && !units) || count>MAX_UNITS ||
        fresh_count>=sizeof fresh_strings/sizeof fresh_strings[0])
        return 0;
    unsigned char *obj=cup_rt_new(CUP_MANAGED_STRING_TAG,4+count*2);
    if (!obj) return 0;
    write_count(obj,count);
    for (uint32_t i=0;i<count;++i) {
        obj[4+i*2]=(unsigned char)units[i];
        obj[5+i*2]=(unsigned char)(units[i]>>8);
    }
    fresh_strings[fresh_count++]=obj;
    return obj;
}

unsigned char *cup_rt_intern_string(const uint16_t *units, uint32_t count)
{
    sync_arena();
    if (!generation || (count && !units) || count > MAX_UNITS)
        return 0;
    uint32_t hash = 2166136261u;
    for (uint32_t i = 0; i < count; ++i)
        hash = (hash ^ units[i]) * 16777619u;
    for (unsigned probe = 0; probe < SLOTS; ++probe) {
        unsigned slot_index = (hash + probe) & (SLOTS - 1u);
        StringSlot *slot = &table[slot_index];
        if (!slot->string) {
            unsigned char *obj = cup_rt_new(CUP_MANAGED_STRING_TAG, 4 + count * 2);
            if (!obj)
                return 0;
            write_count(obj, count);
            for (uint32_t i = 0; i < count; ++i) {
                obj[4 + i * 2] = (unsigned char)units[i];
                obj[5 + i * 2] = (unsigned char)(units[i] >> 8);
            }
            slot->string = obj;
            slot->hash = hash;
            occupied_indices[occupied++] = (uint16_t)slot_index;
            return obj;
        }
        if (slot->hash != hash || read_count(slot->string) != count)
            continue;
        uint32_t i = 0;
        while (i < count && load_unit(slot->string, i) == units[i])
            ++i;
        if (i == count)
            return slot->string;
    }
    return 0;
}
