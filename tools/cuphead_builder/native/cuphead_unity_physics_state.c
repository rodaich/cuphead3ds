#include "cuphead_unity_physics_state.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_create.h"
#include "cuphead_object_arena.h"

enum { BOX_BYTES=16, BODY_BYTES=20, HAS_SIZE=1, HAS_TRIGGER=2 };

static uint32_t word_at(const unsigned char *o, unsigned offset)
{
    uint32_t w = 0;
    for (unsigned i=0; i<4; ++i) w |= (uint32_t)o[offset+i] << (8*i);
    return w;
}

static void put_word(unsigned char *o, unsigned offset, uint32_t word)
{
    for (unsigned i=0; i<4; ++i) o[offset+i] = (unsigned char)(word >> (8*i));
}

static int finite(uint32_t w)
{
    return (w & 0x7f800000u) != 0x7f800000u;
}

static int non_negative(uint32_t bits)
{
    return !(bits >> 31) || bits == 0x80000000u;
}

static unsigned char *add(unsigned char *owner, uint32_t tag, uint32_t size)
{
    if (!cup_u_is_registered_gameobject(owner, CUP_NATIVE_GAMEOBJECT))
        return 0;
    unsigned char *obj = cup_rt_new(tag, size);
    if (!obj || !cup_u_register(obj, owner))
        return 0;
    return obj;
}

static int is_body(uint32_t tag)
{
    return tag == CUP_NATIVE_RIGIDBODY_2D;
}

unsigned char *cup_u_add_box_collider_2d(unsigned char *owner)
{
    return add(owner, CUP_NATIVE_BOX_COLLIDER_2D, BOX_BYTES);
}

unsigned char *cup_u_add_rigidbody_2d(unsigned char *owner)
{
    if (!cup_u_is_registered_gameobject(owner, CUP_NATIVE_GAMEOBJECT)
        || cup_u_get_component(owner, is_body))
        return 0;
    return add(owner, CUP_NATIVE_RIGIDBODY_2D, BODY_BYTES);
}

static int checked(const unsigned char *object, uint32_t tag, unsigned bytes)
{
    return cup_rt_matches_payload(object, tag, bytes) && cup_u_is_registered_component(object, tag);
}

int cup_u_set_box_collider_size(unsigned char *box, const uint32_t size_xy[2])
{
    if (!checked(box, CUP_NATIVE_BOX_COLLIDER_2D, BOX_BYTES) || !size_xy
        || !finite(size_xy[0]) || !finite(size_xy[1]) || !non_negative(size_xy[0]) || !non_negative(size_xy[1]))
        return 0;
    put_word(box, 4, size_xy[0]);
    put_word(box, 8, size_xy[1]);
    box[0] |= HAS_SIZE;
    return 1;
}

int cup_u_set_box_collider_trigger(unsigned char *box, uint32_t trigger)
{
    if (!checked(box, CUP_NATIVE_BOX_COLLIDER_2D, BOX_BYTES) || trigger > 1)
        return 0;
    put_word(box, 12, trigger);
    box[0] |= HAS_TRIGGER;
    return 1;
}

int cup_u_read_box_collider_state(const unsigned char *box, CupBoxCollider2DState *state)
{
    if (!state || !checked(box, CUP_NATIVE_BOX_COLLIDER_2D, BOX_BYTES)
        || box[0] != (HAS_SIZE | HAS_TRIGGER))
        return 0;
    state->size_xy[0] = word_at(box, 4);
    state->size_xy[1] = word_at(box, 8);
    state->is_trigger = word_at(box, 12);
    return 1;
}

static int set_body(unsigned char *body, unsigned field, uint32_t bits)
{
    if (!checked(body, CUP_NATIVE_RIGIDBODY_2D, BODY_BYTES) || !finite(bits))
        return 0;
    put_word(body, 4 + field*4, bits);
    body[0] |= (unsigned char)(1u << field);
    return 1;
}

int cup_u_set_rigidbody_gravity_scale(unsigned char *body, uint32_t bits) { return set_body(body, 0, bits); }
int cup_u_set_rigidbody_drag(unsigned char *body, uint32_t bits) { return non_negative(bits) && set_body(body, 1, bits); }
int cup_u_set_rigidbody_angular_drag(unsigned char *body, uint32_t bits) { return non_negative(bits) && set_body(body, 2, bits); }
int cup_u_set_rigidbody_kinematic(unsigned char *body, uint32_t value) { return value <= 1 && set_body(body, 3, value); }

int cup_u_read_rigidbody_state(const unsigned char *body, CupRigidbody2DState *state)
{
    if (!state || !checked(body, CUP_NATIVE_RIGIDBODY_2D, BODY_BYTES) || body[0] != 15)
        return 0;
    state->gravity_scale = word_at(body, 4);
    state->drag = word_at(body, 8);
    state->angular_drag = word_at(body, 12);
    state->is_kinematic = word_at(body, 16);
    return 1;
}
