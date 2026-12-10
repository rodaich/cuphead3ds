#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"

/* Synthetic wrapper types only. These are not tokens from a game assembly. */
enum { GAME_OBJECT = 0x02000001u, TRANSFORM, MOTOR, CIRCLE, BOX };

static int is_box(uint32_t tag)
{
    return tag == BOX;
}

static int is_collider(uint32_t tag)
{
    return tag == CIRCLE || tag == BOX;
}

#define CHECK(pred) do { if (!(pred)) return __LINE__; } while (0)

int main(void)
{
    _Alignas(8) unsigned char storage[256];
    CHECK(cup_rt_bind_arena(storage, sizeof storage));
    unsigned char *a = cup_rt_new(GAME_OBJECT, 4);
    unsigned char *b = cup_rt_new(GAME_OBJECT, 4);
    unsigned char *ta = cup_rt_new(TRANSFORM, 4);
    unsigned char *tb = cup_rt_new(TRANSFORM, 4);
    unsigned char *motor = cup_rt_new(MOTOR, 4);
    unsigned char *circle = cup_rt_new(CIRCLE, 4);
    unsigned char *box_a = cup_rt_new(BOX, 4);
    unsigned char *box_b = cup_rt_new(BOX, 4);
    CHECK(a && b && ta && tb && motor && circle && box_a && box_b);

    CHECK(!cup_u_register(motor, a)); /* owner must already exist */
    CHECK(cup_u_register(a, a) && cup_u_register(b, b));
    CHECK(cup_u_register(tb, b) && cup_u_register(box_b, b));
    CHECK(cup_u_register(ta, a) && cup_u_register(motor, a));
    CHECK(!cup_u_register(motor, b)); /* one owner per wrapper */
    CHECK(!cup_u_register(circle, motor)); /* a component is not an owner */
    CHECK(cup_u_register(circle, a));
    uint32_t world[4] = {7, 8, 9, 10};
    const uint32_t qa[4] = {0x80000000u, 0u, 0x3f3504f3u, 0x3f3504f3u};
    const uint32_t qb[4] = {0u, 0x3f3504f3u, 0u, 0x3f3504f3u};
    const uint32_t nan[4] = {0x7fc00000u, 0u, 0u, 0u};
    const uint32_t zero[4] = {0u, 0u, 0u, 0x80000000u};
    CHECK(!cup_u_read_transform_rotation(ta, TRANSFORM, world) && world[0] == 7);
    CHECK(!cup_u_publish_transform_rotation(ta, MOTOR, qa));
    CHECK(!cup_u_publish_transform_rotation(a, GAME_OBJECT, qa));
    CHECK(!cup_u_publish_transform_rotation(ta, TRANSFORM, nan));
    CHECK(!cup_u_publish_transform_rotation(ta, TRANSFORM, zero));
    CHECK(cup_u_publish_transform_rotation(ta, TRANSFORM, qa));
    CHECK(!cup_u_read_transform_rotation(tb, TRANSFORM, world) && world[0] == 7);
    CHECK(cup_u_publish_transform_rotation(tb, TRANSFORM, qb));
    CHECK(cup_u_read_transform_rotation(ta, TRANSFORM, world));
    for (unsigned i = 0; i < 4; ++i)
        CHECK(world[i] == qa[i]);
    CHECK(!cup_u_publish_transform_rotation(ta, TRANSFORM, nan));
    CHECK(cup_u_read_transform_rotation(ta, TRANSFORM, world) && world[0] == qa[0]);
    CHECK(cup_u_read_transform_rotation(tb, TRANSFORM, world) && world[1] == qb[1]);

    const uint32_t position[3] = {0x80000000u, 0xc3a00000u, 0u};
    const uint32_t bad_position[3] = {0x3f800000u, 0x7f800000u, 0u};
    uint32_t observed[3] = {19, 23, 29};
    CHECK(!cup_u_read_transform_world_position(ta, TRANSFORM, observed) && observed[0] == 19);
    CHECK(cup_u_publish_transform_world_position(ta, TRANSFORM, position));
    CHECK(!cup_u_publish_transform_world_position(ta, TRANSFORM, bad_position));
    CHECK(cup_u_read_transform_world_position(ta, TRANSFORM, observed));
    CHECK(observed[0] == position[0] && observed[1] == position[1] && observed[2] == position[2]);
    CHECK(!cup_u_read_transform_world_position(tb, TRANSFORM, observed));
    CHECK(cup_u_publish_transform_parent(ta, 0, TRANSFORM));
    CHECK(!cup_u_read_transform_world_position(ta, TRANSFORM, observed));
    CHECK(cup_u_publish_transform_world_position(ta, TRANSFORM, position));
    CHECK(cup_u_publish_transform_rotation(ta, TRANSFORM, qa));
    CHECK(cup_u_publish_transform_rotation(tb, TRANSFORM, qb));
    CHECK(cup_u_publish_transform_parent(ta, 0, TRANSFORM)); /* unchanged parent */
    CHECK(cup_u_read_transform_world_position(ta, TRANSFORM, observed));

    CHECK(cup_u_get_transform(motor, TRANSFORM) == ta);
    CHECK(cup_u_get_transform(ta, TRANSFORM) == ta);
    CHECK(cup_u_get_transform(box_b, TRANSFORM) == tb);
    CHECK(cup_u_get_component(ta, is_box) == 0); /* other owner's box is not a match */
    CHECK(cup_u_get_component(ta, is_collider) == circle);
    CHECK(cup_u_register(box_a, a));
    CHECK(cup_u_get_component(ta, is_box) == box_a);
    CHECK(cup_u_get_component(ta, is_collider) == circle); /* first base-type match wins */
    CHECK(cup_u_get_component(tb, is_collider) == box_b);

    CHECK(cup_u_finalize_destroy(circle));
    CHECK(cup_u_equal(circle, 0));
    CHECK(cup_u_get_component(ta, is_collider) == box_a);
    CHECK(cup_u_finalize_destroy(a));
    CHECK(cup_u_equal(ta, 0) && cup_u_equal(box_a, 0));
    CHECK(!cup_u_read_transform_rotation(ta, TRANSFORM, world));
    CHECK(!cup_u_read_transform_world_position(ta, TRANSFORM, observed));
    CHECK(!cup_u_publish_transform_rotation(ta, TRANSFORM, qb));
    CHECK(cup_u_read_transform_rotation(tb, TRANSFORM, world) && world[1] == qb[1]);
    CHECK(!cup_u_equal(box_b, 0) && cup_u_get_component(tb, is_box) == box_b);

    CHECK(cup_rt_bind_arena(storage, sizeof storage));
    unsigned char *new_owner = cup_rt_new(GAME_OBJECT, 4);
    CHECK(new_owner == a); /* reused address must not inherit old registration */
    CHECK(cup_u_register(new_owner, new_owner));
    CHECK(cup_u_get_component(new_owner, is_box) == 0);
    CHECK(!cup_u_read_transform_rotation(ta, TRANSFORM, world));
    CHECK(!cup_u_read_transform_world_position(ta, TRANSFORM, observed));
    unsigned char *unused = cup_rt_new(TRANSFORM, 4);
    unsigned char *new_transform = cup_rt_new(TRANSFORM, 4);
    CHECK(unused && new_transform == ta);
    CHECK(cup_u_register(new_transform, new_owner));
    CHECK(!cup_u_read_transform_rotation(new_transform, TRANSFORM, world));
    CHECK(!cup_u_read_transform_world_position(new_transform, TRANSFORM, observed));
    return 0;
}
