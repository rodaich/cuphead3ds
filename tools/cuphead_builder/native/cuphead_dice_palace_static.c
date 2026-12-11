#include "cuphead_dice_palace_static.h"
#include "cuphead_object_arena.h"
#include "cuphead_save_slot_array.h"

static uint32_t active_generation;
static uint8_t init_step, first_entry;
static uint32_t chalice_player;
static unsigned char *hearts, *pending_hearts;
static uint32_t pending_generation, attempted_generation;

unsigned char *cup_u_dice_palace_new_hearts(uint32_t count)
{
    uint32_t generation = cup_rt_generation();
    if (count != 3u || !generation || active_generation == generation || pending_generation == generation)
        return 0;
    unsigned char *allocated = cup_rt_new_array(CUP_PLAYERDATA_PUZZLE_ARRAY_TAG,count,4);
    if (allocated) {
        pending_generation = generation;
        pending_hearts = allocated;
    }
    return allocated;
}

int cup_u_dice_palace_publish_hearts(unsigned char *array)
{
    uint32_t generation = cup_rt_generation();
    if (!generation || active_generation == generation || pending_generation != generation ||
        array != pending_hearts || !cup_rt_matches_payload(array,CUP_PLAYERDATA_PUZZLE_ARRAY_TAG,20)) return 0;
    for (uint32_t i=0; i<3u; ++i) {
        const unsigned char *word=cup_rt_array_element(array,CUP_PLAYERDATA_PUZZLE_ARRAY_TAG,i);
        if (!word || word[0] || word[1] || word[2] || word[3]) return 0;
    }
    if (cup_rt_array_element(array,CUP_PLAYERDATA_PUZZLE_ARRAY_TAG,3)) return 0;
    hearts = array;
    pending_hearts = 0;
    active_generation = generation;
    init_step = 1;
    return 1;
}

int cup_u_dice_palace_read_hearts(unsigned char **array)
{
    if (!array || init_step != 4 || active_generation != cup_rt_generation()) return 0;
    *array = hearts;
    return 1;
}

int cup_u_dice_palace_static_store(uint32_t generation, uint32_t site, uint32_t word)
{
    if (!generation || generation != cup_rt_generation()) return 0;
    if (active_generation != generation) return 0;
    if (site == 0x10b638u) {
        if (word != 1u || init_step != 1) return 0;
        first_entry = 1;
        init_step = 2;
        return 1;
    }
    if (site == 0x10b63eu) {
        if (init_step != 2 || word != UINT32_MAX) return 0;
        chalice_player = word;
        init_step = 3;
        return 1;
    }
    if (init_step != 4) return 0;
    switch (site) {
    case 0x10b45cu: case 0x10b4b8u: case 0x10b4feu:
        if (word != 1u) return 0;
        first_entry = 1;
        return 1;
    case 0x10baa1u:
        if (word != 0u) return 0;
        first_entry = 0;
        return 1;
    case 0x5ec32u: case 0x5ec63u:
        if (word != (uint32_t)(site == 0x5ec63u)) return 0;
        break;
    case 0x10b4b2u: case 0x10b4f8u:
        if (word != UINT32_MAX) return 0;
        break;
    default:
        return 0;
    }
    chalice_player = word;
    return 1;
}

int cup_u_dice_palace_static_finish(uint32_t generation)
{
    if (!generation || generation != cup_rt_generation() ||
        generation != active_generation || init_step != 3) return 0;
    init_step = 4;
    return 1;
}

int cup_u_dice_palace_static_read(uint32_t field, uint32_t *word)
{
    if (!word || init_step != 4 || active_generation != cup_rt_generation()) return 0;
    switch (field) {
    case 0x04002642u: *word = first_entry; return 1;
    case 0x04002643u: *word = chalice_player; return 1;
    default: return 0;
    }
}

int cup_u_dice_palace_static_ensure(void (*cctor)(void))
{
    uint32_t now = cup_rt_generation();
    if (!now || !cctor) return 0;
    if (active_generation == now) return init_step == 4;
    if (pending_generation == now || attempted_generation == now) return 0;
    attempted_generation = now;
    cctor();
    return now == cup_rt_generation() && now == active_generation && init_step == 4;
}
