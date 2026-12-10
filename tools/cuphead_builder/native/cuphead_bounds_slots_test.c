#include "cuphead_bounds_slots.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#define CHECK(p) do {if (!(p)) return __LINE__;} while (0)
#define BOX UINT32_C(0x02fffffc)
static _Alignas(8) unsigned char storage[512];

int main(void)
{
    CHECK(cup_rt_bind_arena(storage, sizeof storage));
    unsigned char *dict = cup_rt_new_bounds_slots();
    unsigned char *forged = cup_rt_new(CUP_BOUNDS_SLOTS_TAG,4);
    unsigned char *owner = cup_rt_new(0x02000001u,4);
    unsigned char *box = cup_rt_new(BOX,4);
    unsigned char *other = cup_rt_new(0x02fffffdu,4);
    CHECK(dict && forged && owner && box && other && cup_u_register(owner,owner) && cup_u_register(box,owner));
    uint32_t present = 77;
    unsigned char *selected = owner;
    CHECK(!cup_rt_bounds_slots_get(dict,3,&selected) && selected == owner);
    CHECK(cup_rt_bounds_slots_contains(dict,3,&present) && present == 0);
    CHECK(cup_rt_bounds_slots_add(dict,0,0));
    CHECK(cup_rt_bounds_slots_contains(dict,0,&present) && present == 1);
    CHECK(cup_rt_bounds_slots_get(dict,0,&selected) && selected == 0);
    CHECK(!cup_rt_bounds_slots_add(dict,0,box));
    CHECK(!cup_rt_bounds_slots_add(dict,1,other));
    CHECK(!cup_rt_bounds_slots_add(forged,3,box));
    CHECK(!cup_rt_bounds_slots_add(dict,UINT32_MAX,box));
    CHECK(cup_rt_bounds_slots_add(dict,3,box));
    CHECK(cup_rt_bounds_slots_get(dict,3,&selected) && selected == box);
    CHECK(cup_u_finalize_destroy(owner));
    CHECK(cup_rt_bounds_slots_get(dict,3,&selected) && selected == box && cup_u_equal(selected,0));
    CHECK(cup_rt_bind_arena(storage, sizeof storage));
    CHECK(!cup_rt_bounds_slots_get(dict,3,&selected) && selected == box);
    return 0;
}
