#include "cuphead_save_slot_array.h"
#include "cuphead_object_arena.h"

static uint32_t generation;
static CupSaveSlotArrayRead reader;
static CupSaveSlotArrayWrite writer;
static void *context;
static unsigned busy;

int cup_u_bind_save_slot_array(uint32_t gen, CupSaveSlotArrayRead read, CupSaveSlotArrayWrite write, void *ctx)
{
    if (busy || !gen || gen != cup_rt_generation() || gen == generation || !read || !write)
        return 0;
    generation = gen;
    reader = read;
    writer = write;
    context = ctx;
    return 1;
}

int cup_u_save_slot_array_length(unsigned char *array, uint32_t *length)
{
    return cup_rt_read_mapped_array_count(array, CUP_PLAYERDATA_ARRAY_TAG, 4, 0, length);
}

int cup_u_read_save_slot_array(unsigned char **out)
{
    if (!out || busy || !generation || generation != cup_rt_generation() || !reader)
        return 0;
    unsigned char *value = 0;
    uint32_t count;
    busy = 1;
    const int ok = reader(context,&value);
    busy = 0;
    if (ok != 1 || generation != cup_rt_generation() ||
        (value && !cup_u_save_slot_array_length(value,&count)))
        return 0;
    *out = value;
    return 1;
}

int cup_u_publish_save_slot_array(unsigned char *value)
{
    uint32_t count;
    if (busy || !generation || generation != cup_rt_generation() || !writer ||
        (value && !cup_u_save_slot_array_length(value,&count)))
        return 0;
    busy = 1;
    const int ok = writer(context,value);
    busy = 0;
    return ok == 1 && generation == cup_rt_generation();
}

unsigned char *cup_u_new_save_slot_array(uint32_t length)
{
    if (busy || !generation || generation != cup_rt_generation())
        return 0;
    return cup_rt_new_mapped_array(CUP_PLAYERDATA_ARRAY_TAG,length,4,0);
}

int cup_u_load_save_slot(unsigned char *array, uint32_t ix, unsigned char **out)
{
    if (!out || !generation || generation != cup_rt_generation())
        return 0;
    unsigned char *slot = cup_rt_checked_mapped_element(array,CUP_PLAYERDATA_ARRAY_TAG,ix,4,0);
    if (!slot)
        return 0;
    uint32_t word = slot[0] | (uint32_t)slot[1]<<8 | (uint32_t)slot[2]<<16 | (uint32_t)slot[3]<<24;
    unsigned char *item = (unsigned char *)(uintptr_t)word;
    if (item && cup_rt_typeof(item) != 0x0200040bu)
        return 0;
    *out = item;
    return 1;
}

int cup_u_store_save_slot(unsigned char *array, uint32_t ix, unsigned char *item)
{
    if (!generation || generation != cup_rt_generation())
        return 0;
    unsigned char *slot = cup_rt_checked_mapped_element(array,CUP_PLAYERDATA_ARRAY_TAG,ix,4,0);
    return slot && cup_rt_store_ref(slot,item,0x0200040bu);
}
