#include "cuphead_dice_palace_static.h"
#include "cuphead_object_arena.h"

#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
#define FIRST 0x04002642u
#define PLAYER 0x04002643u
static _Alignas(8) unsigned char arena[128], another[128];

int main(void)
{
    uint32_t word = 42;
    CHECK(!cup_u_dice_palace_static_read(FIRST,&word) && word == 42);
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    const uint32_t g = cup_rt_generation();
    CHECK(!cup_u_dice_palace_static_finish(g));
    CHECK(!cup_u_dice_palace_static_store(g,0x10b63eu,UINT32_MAX));
    CHECK(!cup_u_dice_palace_static_store(g+1,0x10b638u,1));
    CHECK(cup_u_dice_palace_static_store(g,0x10b638u,1));
    CHECK(!cup_u_dice_palace_static_finish(g));
    CHECK(!cup_u_dice_palace_static_store(g,0x10baa1u,0));
    CHECK(!cup_u_dice_palace_static_store(g,0x10b63eu,0));
    CHECK(cup_u_dice_palace_static_store(g,0x10b63eu,UINT32_MAX));
    CHECK(!cup_u_dice_palace_static_read(PLAYER,&word) && word == 42);
    CHECK(cup_u_dice_palace_static_finish(g));
    CHECK(cup_u_dice_palace_static_read(FIRST,&word) && word == 1);
    CHECK(cup_u_dice_palace_static_read(PLAYER,&word) && word == UINT32_MAX);
    CHECK(!cup_u_dice_palace_static_finish(g));
    CHECK(!cup_u_dice_palace_static_store(g,0x10b638u,1));
    CHECK(cup_u_dice_palace_static_store(g,0x5ec63u,1));
    CHECK(cup_u_dice_palace_static_store(g,0x10baa1u,0));
    CHECK(cup_u_dice_palace_static_read(PLAYER,&word) && word == 1);
    CHECK(cup_u_dice_palace_static_read(FIRST,&word) && word == 0);
    CHECK(!cup_u_dice_palace_static_store(g,0x23c951u,0));
    CHECK(!cup_u_dice_palace_static_store(g,0x5ec32u,UINT32_MAX));
    CHECK(cup_u_dice_palace_static_store(g,0x10b4b2u,UINT32_MAX));
    CHECK(cup_u_dice_palace_static_store(g,0x10b4b8u,1));
    CHECK(cup_u_dice_palace_static_read(PLAYER,&word) && word == UINT32_MAX);
    CHECK(cup_u_dice_palace_static_read(FIRST,&word) && word == 1);
    CHECK(!cup_u_dice_palace_static_read(PLAYER+1,&word) && word == 1);
    CHECK(cup_rt_bind_arena(another,sizeof another));
    CHECK(!cup_u_dice_palace_static_read(FIRST,&word) && word == 1);
    CHECK(!cup_u_dice_palace_static_store(g,0x10b45cu,1));
    return 0;
}
