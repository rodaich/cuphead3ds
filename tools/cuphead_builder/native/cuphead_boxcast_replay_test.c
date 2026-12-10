#include "cuphead_boxcast_replay.h"
#include "cuphead_object_arena.h"

#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
#define HIT_ARRAY 0x02d00001u
#define BOX 0x02fffffcu
#define CIRCLE 0x02fffffdu

static _Alignas(8) unsigned char storage[4096];

static uint32_t word(const unsigned char *p)
{
    uint32_t x = 0;
    for (unsigned i = 0; i < 4; ++i)
        x |= (uint32_t)p[i] << (i * 8);
    return x;
}

int main(void)
{
    CHECK(cup_rt_bind_arena(storage, sizeof storage));
    unsigned char *array = cup_rt_new_mapped_array(HIT_ARRAY, 25, 36, 32);
    unsigned char *wrong = cup_rt_new_mapped_array(HIT_ARRAY, 25, 40, 32);
    unsigned char *box = cup_rt_new(BOX, 4), *circle = cup_rt_new(CIRCLE, 4);
    CHECK(array && wrong && box && circle);
    const CupBoxCastQuery query = {{0x80000000u, 0x3f800000u, 0x40000000u, 0x3f800000u,
                                   0u, 0u, 0xbf800000u, 0x7f800000u}, 0x00100000u};
    const CupBoxCastHit hits[] = {
        {{0u, 0u, 0x40400000u, 0x80000000u, 0u, 0x3f800000u, 0x3e800000u, 0x3e000000u}, box, BOX},
        {{0u, 0u, 0x40800000u, 0u, 0u, 0x3f800000u, 0x3f000000u, 0x3e800000u}, circle, CIRCLE},
    };
    const CupOriginalBoxCast transcript[] = {
        {query, hits, 2, CUP_CAST_NONALLOC}, {query, 0, 0, CUP_CAST_NONALLOC}
    };
    CupBoxCastReplay replay;
    uint32_t count = 99;
    unsigned char *first = cup_rt_array_element(array, HIT_ARRAY, 0);
    unsigned char *second = cup_rt_array_element(array, HIT_ARRAY, 1);
    unsigned char *tail = cup_rt_array_element(array, HIT_ARRAY, 2);
    tail[0] = 47;
    CHECK(cup_boxcast_replay_init(&replay, 50, transcript, 2));
    CHECK(!cup_boxcast_replay_finish(&replay));
    CHECK(cup_boxcast_replay_read(&replay, 50, &query, array, HIT_ARRAY, &count) && count == 2);
    CHECK(word(first+8) == 0x40400000u && word(first+12) == 0x80000000u);
    CHECK(word(first+32) == (uint32_t)(uintptr_t)box);
    CHECK(word(second+8) == 0x40800000u && word(second+32) == (uint32_t)(uintptr_t)circle);
    CHECK(tail[0] == 47 && !cup_boxcast_replay_finish(&replay));
    CHECK(cup_boxcast_replay_read(&replay, 50, &query, array, HIT_ARRAY, &count) && count == 0);
    CHECK(word(first+8) == 0x40400000u && tail[0] == 47 && cup_boxcast_replay_finish(&replay));
    count = 99;
    CupBoxCastQuery bad = query;
    bad.layer_mask = 0;
    CHECK(cup_boxcast_replay_init(&replay, 50, transcript, 2));
    CHECK(!cup_boxcast_replay_read(&replay, 50, &bad, array, HIT_ARRAY, &count));
    CHECK(!cup_boxcast_replay_read(&replay, 50, &query, array, HIT_ARRAY, &count));
    CHECK(count == 99 && !cup_boxcast_replay_finish(&replay) && word(first+8) == 0x40400000u);
    CHECK(cup_boxcast_replay_init(&replay, 50, transcript, 2));
    CHECK(!cup_boxcast_replay_read(&replay, 50, &query, wrong, HIT_ARRAY, &count));
    CHECK(cup_boxcast_replay_init(&replay, 50, transcript, 2));
    CHECK(!cup_boxcast_replay_read(&replay, 51, &query, array, HIT_ARRAY, &count));
    CHECK(cup_boxcast_replay_init(&replay, 50, transcript, 2));
    CHECK(cup_rt_bind_arena(storage, sizeof storage));
    CHECK(!cup_boxcast_replay_read(&replay, 50, &query, array, HIT_ARRAY, &count) && count == 99);

    array = cup_rt_new_mapped_array(HIT_ARRAY, 25, 36, 32);
    box = cup_rt_new(BOX, 4);
    CHECK(array && box);
    const CupBoxCastHit selected = {{0u,0x80000000u,0x40a00000u,0u,0u,0x3f800000u,
                                     0x3f000000u,0x3e800000u},box,BOX};
    static const CupBoxCastHit miss = {{0u,0u,0u,0u,0u,0u,0u,0u},0,0};
    const CupOriginalBoxCast mixed[] = {
        {query, &selected, 1, CUP_CAST_SINGLE},
        {query, &miss, 1, CUP_CAST_SINGLE},
        {query, &selected, 1, CUP_CAST_NONALLOC},
    };
    CupBoxCastQuery packed;
    CHECK(cup_boxcast_query_pack(&packed,query.words,query.words+2,0.f,query.words+5,
                                 __builtin_inff(),query.layer_mask));
    CHECK(packed.words[7] == 0x7f800000u && packed.words[0] == 0x80000000u);
    CHECK(cup_boxcast_query_pack(&packed,query.words,query.words+2,-0.f,query.words+5,
                                 __builtin_inff(),query.layer_mask));
    CHECK(packed.words[4] == 0x80000000u);
    uint32_t raw[8] = {99,99,99,99,99,99,99,99};
    unsigned char *hit = box;
    CHECK(cup_boxcast_replay_init(&replay, 51, mixed, 3));
    CHECK(!cup_boxcast_replay_read(&replay, 51, &query, array, HIT_ARRAY, &count));
    CHECK(!cup_boxcast_replay_read_single(&replay, 51, &query, raw, &hit));
    CHECK(raw[0] == 99 && hit == box && !cup_boxcast_replay_finish(&replay));
    CHECK(cup_boxcast_replay_init(&replay, 51, mixed, 3));
    CHECK(!cup_boxcast_replay_read_single(&replay, 51, &packed, raw, &hit));
    CHECK(raw[0] == 99 && hit == box);
    CHECK(cup_boxcast_replay_init(&replay, 51, mixed, 3));
    CHECK(cup_boxcast_replay_read_single(&replay, 51, &query, raw, &hit));
    CHECK(hit == box && raw[1] == 0x80000000u && raw[2] == 0x40a00000u);
    CHECK(cup_boxcast_replay_read_single(&replay, 51, &query, raw, &hit));
    CHECK(hit == 0 && raw[1] == 0u && raw[2] == 0u);
    CHECK(cup_boxcast_replay_read(&replay, 51, &query, array, HIT_ARRAY, &count) && count == 1);
    CHECK(cup_boxcast_replay_finish(&replay));
    CupOriginalBoxCast invalid_single = {query, 0, 0, CUP_CAST_SINGLE};
    raw[0] = 99;
    CHECK(cup_boxcast_replay_init(&replay, 51, &invalid_single, 1));
    CHECK(!cup_boxcast_replay_read_single(&replay, 51, &query, raw, &hit));
    CHECK(raw[0] == 99 && hit == 0 && !cup_boxcast_replay_finish(&replay));
    const CupBoxCastHit wrong_tag = {{0u,0u,0u,0u,0u,0u,0u,0u},box,CIRCLE};
    invalid_single.hits = &wrong_tag;
    invalid_single.count = 1;
    CHECK(cup_boxcast_replay_init(&replay, 51, &invalid_single, 1));
    CHECK(!cup_boxcast_replay_read_single(&replay, 51, &query, raw, &hit));
    CHECK(raw[0] == 99 && hit == 0);
    static const CupBoxCastHit forged_miss = {{0x80000000u,0u,0u,0u,0u,0u,0u,0u},0,0};
    invalid_single.hits = &forged_miss;
    CHECK(cup_boxcast_replay_init(&replay, 51, &invalid_single, 1));
    CHECK(!cup_boxcast_replay_read_single(&replay, 51, &query, raw, &hit));
    CHECK(raw[0] == 99 && hit == 0);
    return 0;
}
