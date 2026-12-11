#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
#define TEST_BEHAVIOUR 0x02000001u
static _Alignas(8) unsigned char arena[32768], second[128];
static unsigned char *retired_owner, *retired_transform, *retired_component;
static unsigned char *live_owner, *live_transform, *live_component;

static int make_one(unsigned char **owner,unsigned char **transform,unsigned char **component)
{
    *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    *transform=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    *component=cup_rt_new(TEST_BEHAVIOUR,4);
    return *owner && *transform && *component && cup_u_register(*owner,*owner) &&
        cup_u_register(*transform,*owner) && cup_u_register(*component,*owner);
}

int main(void)
{
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    /* Model a previous scene's native removals, keeping all managed pointers
     * allocated. Cross the old 256-slot cap before creating a live actor. */
    for (unsigned n=0;n<128;++n) {
        unsigned char *owner=0,*transform=0,*component=0;
        CHECK(make_one(&owner,&transform,&component));
        CHECK(cup_u_finalize_destroy(owner));
        if (!n) {
            retired_owner=owner;
            retired_transform=transform;
            retired_component=component;
        }
    }
    CHECK(make_one(&live_owner,&live_transform,&live_component));
    CHECK(cup_u_publish_transform_parent(live_transform,0,CUP_NATIVE_TRANSFORM));
    unsigned char *observed=0;
    CHECK(cup_u_read_component_gameobject(live_component,&observed) && observed==live_owner &&
          cup_u_get_transform(live_owner,CUP_NATIVE_TRANSFORM)==live_transform);
    CHECK(cup_u_is_known_component(retired_component,TEST_BEHAVIOUR) &&
          !cup_u_is_registered_component(retired_component,TEST_BEHAVIOUR) &&
          !cup_u_is_registered_gameobject(retired_owner,CUP_NATIVE_GAMEOBJECT) &&
          !cup_u_register(retired_transform,live_owner) && cup_u_equal(retired_component,0));
    CHECK(cup_rt_bind_arena(second,sizeof second));
    CHECK(!cup_u_is_known_component(retired_component,TEST_BEHAVIOUR));
    CHECK(make_one(&live_owner,&live_transform,&live_component));
    CHECK(cup_u_read_component_gameobject(live_component,&observed) && observed==live_owner);
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    CHECK(!cup_u_is_known_component(retired_component,TEST_BEHAVIOUR));
    CHECK(make_one(&live_owner,&live_transform,&live_component));
    CHECK(live_owner==retired_owner && live_transform==retired_transform && live_component==retired_component &&
          cup_u_is_registered_component(live_component,TEST_BEHAVIOUR) &&
          !cup_u_equal(live_component,0));
    return 0;
}
