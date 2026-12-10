#include "cuphead_object_arena.h"
#include "cuphead_transform_list_growth.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
static _Alignas(8) unsigned char arena[1024], small[128];

static int state_is(unsigned char *list, uint32_t n, uint32_t cap, uint32_t ver)
{
    CupTransformGrowthState state;
    return cup_transform_growth_read_state(list, &state) && state.size == n
        && state.capacity == cap && state.version == ver;
}

static unsigned char *new_transform(unsigned char **owner)
{
    *owner = cup_rt_new(CUP_NATIVE_GAMEOBJECT, 4);
    unsigned char *t = cup_rt_new(CUP_NATIVE_TRANSFORM, 4);
    return *owner && t && cup_u_register(*owner, *owner) && cup_u_register(t, *owner) ? t : 0;
}

int main(void)
{
    CHECK(!cup_transform_growth_create());
    CHECK(cup_rt_bind_arena(arena, sizeof arena));
    unsigned char *owner1, *owner2, *owner3;
    unsigned char *one = new_transform(&owner1), *two = new_transform(&owner2),
        *three = new_transform(&owner3);
    unsigned char *unregistered = cup_rt_new(CUP_NATIVE_TRANSFORM, 4);
    unsigned char *main_list = cup_transform_growth_create(), *null_list = cup_transform_growth_create();
    unsigned char *tomb_list = cup_transform_growth_create();
    CHECK(one && two && three && unregistered && main_list && null_list && tomb_list);
    CHECK(state_is(main_list, 0, 0, 0));
    CHECK(!cup_transform_growth_add(main_list, unregistered));
    CHECK(!cup_transform_growth_add(main_list, owner1));
    CHECK(state_is(main_list, 0, 0, 0));
    uint32_t found = 7;
    CHECK(!cup_transform_growth_contains(main_list, unregistered, &found) && found == 7);
    unsigned char *value = one;
    CHECK(!cup_transform_growth_get(main_list, 0, &value) && value == one);
    CHECK(cup_transform_growth_contains(main_list, 0, &found) && found == 0);

    unsigned char *expected[] = {one, 0, two, one, three, 0, two, one, three, 0};
    for (uint32_t i = 0; i < 4; ++i)
        CHECK(cup_transform_growth_add(main_list, expected[i]) && state_is(main_list, i+1, 4, i+1));
    CHECK(cup_u_finalize_destroy(owner1) && cup_u_finalize_destroy(two));
    CHECK(cup_u_is_known_component(one, CUP_NATIVE_TRANSFORM));
    CHECK(cup_u_is_known_component(two, CUP_NATIVE_TRANSFORM));
    CHECK(!cup_u_is_known_component(unregistered, CUP_NATIVE_TRANSFORM));
    CHECK(!cup_u_is_known_component(owner1, CUP_NATIVE_GAMEOBJECT));
    CHECK(!cup_u_is_known_component(one, CUP_NATIVE_GAMEOBJECT));
    for (uint32_t i = 4; i < 10; ++i)
        CHECK(cup_transform_growth_add(main_list, expected[i])
            && state_is(main_list, i+1, i<8 ? 8 : 16, i+1));
    for (uint32_t i = 0; i < 10; ++i)
        CHECK(cup_transform_growth_get(main_list, i, &value) && value == expected[i]);
    CHECK(cup_transform_growth_contains(main_list, two, &found) && found == 1);
    CHECK(cup_transform_growth_add(null_list, 0) && cup_transform_growth_add(tomb_list, one));
    CHECK(cup_transform_growth_contains(null_list, one, &found) && found == 0);
    CHECK(cup_transform_growth_contains(tomb_list, 0, &found) && found == 1);
    CHECK(cup_transform_growth_contains(tomb_list, two, &found) && found == 0);
    CHECK(cup_transform_growth_contains(tomb_list, one, &found) && found == 1);
    unsigned char *forged = cup_rt_new(CUP_NATIVE_GROWING_TRANSFORM_LIST, 1);
    CHECK(forged && !cup_transform_growth_add(forged, 0));

    CHECK(cup_rt_bind_arena(small, sizeof small));
    CHECK(!cup_u_is_known_component(one, CUP_NATIVE_TRANSFORM));
    CHECK(!cup_transform_growth_add(main_list, 0));
    CHECK(!cup_transform_growth_contains(main_list, 0, &found) && found == 1);
    unsigned char *oom = cup_transform_growth_create();
    CHECK(oom);
    for (unsigned i = 0; i < 4; ++i)
        CHECK(cup_transform_growth_add(oom, 0));
    CHECK(cup_rt_new(0x02000001u, 24));
    CHECK(!cup_transform_growth_add(oom, 0) && state_is(oom, 4, 4, 4));
    for (unsigned i = 0; i < 4; ++i)
        CHECK(cup_transform_growth_get(oom, i, &value) && !value);
    return 0;
}
