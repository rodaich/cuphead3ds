#include "cuphead_save_slot_array.h"
#include "cuphead_object_arena.h"
static _Alignas(8) unsigned char arena[512], other[512];
static unsigned char *storage;
static unsigned ready, writes;
static int read(void *ctx,unsigned char **out) {
    if (!ready || ctx!=&storage || cup_u_read_save_slot_array(out)) return 0;
    *out=storage;
    return 1;
}
static int write(void *ctx,unsigned char *value) {
    if (!ready || ctx!=&storage) return 0;
    storage=value;
    writes++;
    return 1;
}
int main(void) {
    unsigned char *out=arena;
    uint32_t count=90;
    if (!cup_rt_bind_arena(arena,sizeof arena) ||
        cup_u_read_save_slot_array(&out) || out!=arena ||
        cup_u_new_save_slot_array(3)) return 1;
    uint32_t gen=cup_rt_generation();
    if (!cup_u_bind_save_slot_array(gen,read,write,&storage) ||
        cup_u_bind_save_slot_array(gen,read,write,&storage) ||
        cup_u_read_save_slot_array(&out) || out!=arena) return 2;
    ready=1;
    if (!cup_u_read_save_slot_array(&out) || out) return 3;
    unsigned char *a=cup_u_new_save_slot_array(3), *v=cup_rt_new(0x0200040b,104),
        *wrong=cup_rt_new(0x0200040c,4), *malformed=cup_rt_new_mapped_array(CUP_PLAYERDATA_ARRAY_TAG,3,8,0);
    if (!a || !v || !wrong || !malformed || cup_u_publish_save_slot_array(malformed) ||
        writes || !cup_u_publish_save_slot_array(a) || writes!=1 ||
        !cup_u_read_save_slot_array(&out) || out!=a ||
        !cup_u_save_slot_array_length(a,&count) || count!=3) return 4;
    if (cup_u_store_save_slot(a,0,wrong) || !cup_u_load_save_slot(a,0,&out) ||
        out || !cup_u_store_save_slot(a,1,v) || !cup_u_load_save_slot(a,1,&out) ||
        out!=v || cup_u_load_save_slot(a,3,&out) || out!=v ||
        cup_u_load_save_slot(a,UINT32_MAX,&out) || out!=v ||
        !cup_u_publish_save_slot_array(0) || writes!=2 ||
        !cup_u_read_save_slot_array(&out) || out) return 5;
    unsigned char *puzzle=cup_u_new_playerdata_puzzle(3),
        *empty=cup_rt_new_array(CUP_PLAYERDATA_PUZZLE_ARRAY_TAG,0,4);
    if (!puzzle || !empty || !cup_u_read_playerdata_puzzle(v,&out) || out ||
        cup_u_read_playerdata_puzzle(wrong,&out) || out ||
        cup_u_new_playerdata_puzzle(2) || cup_u_write_playerdata_puzzle(v,empty) ||
        cup_u_write_playerdata_puzzle(wrong,puzzle) ||
        !cup_u_write_playerdata_puzzle(v,puzzle) ||
        !cup_u_read_playerdata_puzzle(v,&out) || out!=puzzle ||
        !cup_u_playerdata_puzzle_length(out,&count) || count!=3 ||
        !cup_u_playerdata_puzzle_length(empty,&count) || count!=0) return 7;
    unsigned char *word=cup_rt_array_element(puzzle,CUP_PLAYERDATA_PUZZLE_ARRAY_TAG,2);
    if (!word || word[0] || word[1] || word[2] || word[3] ||
        !cup_u_store_playerdata_puzzle_word(puzzle,2,0x81234567u) ||
        cup_u_store_playerdata_puzzle_word(puzzle,3,4) ||
        cup_u_store_playerdata_puzzle_word(puzzle,UINT32_MAX,4) ||
        word[0]!=0x67 || word[1]!=0x45 || word[2]!=0x23 || word[3]!=0x81) return 9;
    puzzle[4]=8;
    if (cup_u_playerdata_puzzle_length(puzzle,&count) || count ||
        cup_u_read_playerdata_puzzle(v,&out) || out!=puzzle) return 8;
    out=0;
    storage=wrong;
    if (cup_u_read_save_slot_array(&out) || out ||
        !cup_rt_bind_arena(other,sizeof other) ||
        cup_u_read_save_slot_array(&out) || cup_u_publish_save_slot_array(a)) return 6;
    return 0;
}
