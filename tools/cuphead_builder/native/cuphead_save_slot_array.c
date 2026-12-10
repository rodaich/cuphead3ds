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

int cup_u_playerdata_puzzle_length(const unsigned char *array, uint32_t *out)
{
    uint32_t size;
    if (!out || !cup_rt_read_payload_size(array,CUP_PLAYERDATA_PUZZLE_ARRAY_TAG,&size) ||
        size < 8 || (size & 3u))
        return 0;
    uint32_t count=array[0] | (uint32_t)array[1]<<8 | (uint32_t)array[2]<<16 | (uint32_t)array[3]<<24;
    if (array[4]!=4 || array[5] || array[6] || array[7] || count!=(size-8)/4u)
        return 0;
    *out=count;
    return 1;
}

int cup_u_read_playerdata_puzzle(unsigned char *owner, unsigned char **out)
{
    if (!out || !cup_rt_matches_payload(owner,0x0200040bu,104u))
        return 0;
    const unsigned char *slot=owner+16;
    uint32_t raw=slot[0] | (uint32_t)slot[1]<<8 | (uint32_t)slot[2]<<16 | (uint32_t)slot[3]<<24;
    unsigned char *array=(unsigned char *)(uintptr_t)raw;
    uint32_t size;
    if (array && !cup_u_playerdata_puzzle_length(array,&size))
        return 0;
    *out=array;
    return 1;
}

unsigned char *cup_u_new_playerdata_puzzle(uint32_t count)
{
    if (count!=3u)
        return 0;
    return cup_rt_new_array(CUP_PLAYERDATA_PUZZLE_ARRAY_TAG,count,4);
}

int cup_u_write_playerdata_puzzle(unsigned char *owner,unsigned char *array)
{
    uint32_t count;
    return cup_rt_matches_payload(owner,0x0200040bu,104u) &&
        cup_u_playerdata_puzzle_length(array,&count) && count==3u &&
        cup_rt_store_ref(owner+16,array,CUP_PLAYERDATA_PUZZLE_ARRAY_TAG);
}

int cup_u_store_playerdata_puzzle_word(unsigned char *array,uint32_t ix,uint32_t value)
{
    uint32_t count;
    if (!cup_u_playerdata_puzzle_length(array,&count) || count!=3u || ix>=count)
        return 0;
    unsigned char *slot=cup_rt_array_element(array,CUP_PLAYERDATA_PUZZLE_ARRAY_TAG,ix);
    if (!slot)
        return 0;
    for (unsigned i=0;i<4;i++)
        slot[i]=(unsigned char)(value>>(8u*i));
    return 1;
}
