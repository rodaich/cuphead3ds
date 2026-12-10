#include "cuphead_levels_enumerator.h"
#include "cuphead_object_arena.h"

#define CHECK(p) do { if (!(p)) return __LINE__; } while (0)
static _Alignas(8) unsigned char arena[2048], replacement[2048];

static void put(unsigned char *p, uint32_t bits)
{
    for (unsigned i=0; i<4; ++i)
        p[i]=(unsigned char)(bits >> (i*8));
}

int main(void)
{
    static const uint32_t values[]={0,0,UINT32_C(0x80000000),UINT32_MAX,4};
    CHECK(cup_rt_bind_arena(arena,24));
    unsigned char *empty=cup_rt_new_array(CUP_LEVELS_ARRAY_TAG,0,4);
    CHECK(empty);
    uint32_t checkpoint=cup_rt_allocation_checkpoint();
    CHECK(!cup_levels_enumerator_create(empty) && cup_rt_allocation_checkpoint()==checkpoint);
    CHECK(cup_rt_bind_arena(arena,sizeof(arena)));
    empty=cup_rt_new_array(CUP_LEVELS_ARRAY_TAG,0,4);
    unsigned char *levels=cup_rt_new_array(CUP_LEVELS_ARRAY_TAG,5,4);
    unsigned char *untyped=cup_rt_new_array(CUP_LEVELS_ARRAY_TAG+1,5,4);
    CHECK(empty && levels && untyped && !cup_levels_enumerator_create(untyped));
    CHECK(!cup_levels_enumerator_create(levels+8));
    for (unsigned i=0; i<5; ++i)
        put(cup_rt_array_element(levels,CUP_LEVELS_ARRAY_TAG,i),values[i]);

    unsigned char *a=cup_levels_enumerator_create(levels), *b=cup_levels_enumerator_create(levels);
    unsigned char *zero=cup_levels_enumerator_create(empty);
    uint32_t bits=123;
    CHECK(a && b && a!=b && zero);
    CHECK(!cup_levels_enumerator_current_bits(a,&bits) && bits==123);
    CHECK(!cup_levels_enumerator_current_bits(zero,&bits) && bits==123);
    CHECK(cup_levels_enumerator_move_next(zero)==CUP_LEVELS_CURSOR_DONE);
    CHECK(cup_levels_enumerator_move_next(zero)==CUP_LEVELS_CURSOR_DONE);
    CHECK(!cup_levels_enumerator_current_bits(zero,&bits) && bits==123);
    for (unsigned i=0; i<5; ++i) {
        CHECK(cup_levels_enumerator_move_next(a)==CUP_LEVELS_CURSOR_ADVANCED);
        CHECK(cup_levels_enumerator_current_bits(a,&bits) && bits==values[i]);
        bits=0x11223344u;
        CHECK(cup_levels_enumerator_current_bits(a,&bits) && bits==values[i]);
        CHECK(!cup_levels_enumerator_current_bits(b,&bits) && bits==values[i]);
    }
    CHECK(cup_levels_enumerator_move_next(a)==CUP_LEVELS_CURSOR_DONE);
    CHECK(cup_levels_enumerator_move_next(a)==CUP_LEVELS_CURSOR_DONE);
    CHECK(!cup_levels_enumerator_current_bits(a,&bits) && bits==4);
    CHECK(cup_levels_enumerator_move_next(b)==CUP_LEVELS_CURSOR_ADVANCED);
    CHECK(cup_levels_enumerator_current_bits(b,&bits) && bits==0);
    put(b+8,6);
    CHECK(cup_levels_enumerator_move_next(b)==CUP_LEVELS_CURSOR_INVALID);
    CHECK(!cup_levels_enumerator_current_bits(b,&bits) && !bits);
    CHECK(cup_levels_enumerator_move_next(levels)==CUP_LEVELS_CURSOR_INVALID);

    CHECK(cup_rt_bind_arena(replacement,sizeof(replacement)));
    CHECK(!cup_levels_enumerator_create(levels));
    CHECK(cup_levels_enumerator_move_next(a)==CUP_LEVELS_CURSOR_INVALID);
    return 0;
}
