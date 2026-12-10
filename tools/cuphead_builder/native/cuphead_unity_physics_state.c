#include "cuphead_unity_physics_state.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_create.h"
#include "cuphead_object_arena.h"

enum { BOX_BYTES=28, BODY_BYTES=20, HAS_SIZE=1, HAS_TRIGGER=2, HAS_ENABLED=4,
       HAS_GEOMETRY=8, HAS_SIMULATED=16 };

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
        || (box[0] & ~(HAS_ENABLED | HAS_GEOMETRY)) != (HAS_SIZE | HAS_TRIGGER))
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
    if (!state || !checked(body, CUP_NATIVE_RIGIDBODY_2D, BODY_BYTES) || (body[0] & ~HAS_SIMULATED) != 15)
        return 0;
    state->gravity_scale = word_at(body, 4);
    state->drag = word_at(body, 8);
    state->angular_drag = word_at(body, 12);
    state->is_kinematic = word_at(body, 16);
    return 1;
}

int cup_u_publish_box_collider_enabled(unsigned char *box, uint32_t enabled)
{
    if (!checked(box,CUP_NATIVE_BOX_COLLIDER_2D,BOX_BYTES) || enabled > 1)
        return 0;
    box[1] = (unsigned char)enabled;
    box[0] |= HAS_ENABLED;
    return 1;
}

int cup_u_publish_rigidbody_simulated(unsigned char *body, uint32_t simulated)
{
    if (!checked(body,CUP_NATIVE_RIGIDBODY_2D,BODY_BYTES) || simulated > 1)
        return 0;
    body[1] = (unsigned char)simulated;
    body[0] |= HAS_SIMULATED;
    return 1;
}

int cup_u_publish_box_collider_geometry(unsigned char *box, const uint32_t offset_xy[2],
                                        uint32_t edge_radius)
{
    if (!checked(box,CUP_NATIVE_BOX_COLLIDER_2D,BOX_BYTES) || !offset_xy ||
        !finite(offset_xy[0]) || !finite(offset_xy[1]) ||
        !finite(edge_radius) || !non_negative(edge_radius))
        return 0;
    uint32_t x=offset_xy[0], y=offset_xy[1];
    put_word(box,16,x);
    put_word(box,20,y);
    put_word(box,24,edge_radius);
    box[0] |= HAS_GEOMETRY;
    return 1;
}

int cup_u_read_verified_box_collider_offset(const unsigned char *box,uint32_t out[2])
{
    if (!out || !checked(box,CUP_NATIVE_BOX_COLLIDER_2D,BOX_BYTES) || !(box[0]&HAS_GEOMETRY))
        return 0;
    const uint32_t x=word_at(box,16), y=word_at(box,20), radius=word_at(box,24);
    if (!finite(x) || !finite(y) || !finite(radius) || !non_negative(radius))
        return 0;
    out[0]=x;
    out[1]=y;
    return 1;
}

static int zero_word(uint32_t w) { return (w & 0x7fffffffu) == 0; }

static double real_word(uint32_t w)
{
    union { uint32_t bits; float f; } value = {.bits=w};
    return (double)value.f;
}

static int identity_basis(const CupTransformPoseWords *p)
{
    return zero_word(p->rotation[0]) && zero_word(p->rotation[1]) && zero_word(p->rotation[2]) &&
           (p->rotation[3] & 0x7fffffffu) == 0x3f800000u &&
           p->scale[0] == 0x3f800000u && p->scale[1] == 0x3f800000u && p->scale[2] == 0x3f800000u;
}

static int aligned_path(const unsigned char *transform, CupTransformPoseWords *leaf)
{
    const unsigned char *node=transform;
    if (!cup_u_transform_is_plain(node) ||
        !cup_u_read_complete_world_pose(node,leaf) || !identity_basis(leaf))
        return 0;
    for (unsigned depth=0; depth<256; ++depth) {
        unsigned char *parent;
        CupTransformPoseWords pose;
        if (!cup_u_read_transform_parent(node,CUP_NATIVE_TRANSFORM,&parent))
            return 0;
        if (!parent)
            return 1;
        if (!cup_u_transform_is_plain(parent) ||
            !cup_u_read_complete_world_pose(parent,&pose) || !identity_basis(&pose))
            return 0;
        node=parent;
    }
    return 0;
}

int cup_u_read_aligned_boundary_interval(const unsigned char *box,
                                         const unsigned char *transform,
                                         CupBoundaryInterval2D *out)
{
    CupBoxCollider2DState collider;
    CupTransformPoseWords pose;
    unsigned char *box_owner, *transform_owner;
    if (!out || !cup_u_read_box_collider_state(box,&collider) || !(box[0] & HAS_GEOMETRY) ||
        !zero_word(word_at(box,24)) ||
        !cup_u_read_component_gameobject(box,&box_owner) ||
        !cup_u_read_component_gameobject(transform,&transform_owner) || box_owner != transform_owner ||
        !aligned_path(transform,&pose))
        return 0;
    double lo[2], hi[2];
    for (unsigned axis=0; axis<2; ++axis) {
        uint32_t offset=word_at(box,16+4*axis), size=collider.size_xy[axis];
        if (!finite(pose.position[axis]) || !finite(offset) ||
            !finite(size) || !non_negative(size) || zero_word(size))
            return 0;
        double midpoint=real_word(pose.position[axis])+real_word(offset);
        double half=real_word(size)*0.5;
        lo[axis]=midpoint-half;
        hi[axis]=midpoint+half;
        if (!(lo[axis] < hi[axis])) return 0;
    }
    for (unsigned axis=0; axis<2; ++axis) {
        out->min_xy[axis]=lo[axis];
        out->max_xy[axis]=hi[axis];
    }
    return 1;
}

int cup_u_filter_owned_boundary_box(const unsigned char *box, const unsigned char *body,
                                     const unsigned char *transform, uint32_t layer_mask,
                                     uint32_t queries_hit_triggers, uint32_t *passes)
{
    CupBoxCollider2DState collider;
    unsigned char *box_owner, *body_owner, *transform_owner;
    uint32_t active, layer;
    if (!passes || queries_hit_triggers > 1 ||
        !cup_u_read_box_collider_state(box,&collider) || !(box[0] & HAS_ENABLED) || box[1] > 1 ||
        !checked(body,CUP_NATIVE_RIGIDBODY_2D,BODY_BYTES) || !(body[0] & HAS_SIMULATED) || body[1] > 1 ||
        !cup_u_transform_is_plain(transform) ||
        !cup_u_read_component_gameobject(box,&box_owner) ||
        !cup_u_read_component_gameobject(body,&body_owner) ||
        !cup_u_read_component_gameobject(transform,&transform_owner) ||
        box_owner != body_owner || box_owner != transform_owner ||
        !cup_u_read_gameobject_layer(box_owner,&layer) || layer >= 32 ||
        !cup_u_read_transform_owner_active_in_hierarchy(transform,CUP_NATIVE_TRANSFORM,&active))
        return 0;
    *passes = active && box[1] && body[1] && ((layer_mask >> layer) & 1u) &&
              (!collider.is_trigger || queries_hit_triggers);
    return 1;
}

int cup_u_confirm_empty_boundary_cast(const CupOwnedBoundaryBox *boxes, uint32_t count,
                                       uint32_t completely_enumerated_layers, uint32_t query_layers,
                                       uint32_t queries_hit_triggers, uint32_t *empty)
{
    if (!empty || count > 256 || (count && !boxes) || queries_hit_triggers > 1 ||
        (query_layers & ~completely_enumerated_layers))
        return 0;
    uint32_t any = 0;
    for (uint32_t i = 0; i < count; ++i) {
        uint32_t eligible;
        for (uint32_t j = 0; j < i; ++j)
            if (boxes[i].box == boxes[j].box)
                return 0;
        if (!cup_u_filter_owned_boundary_box(boxes[i].box,boxes[i].body,boxes[i].transform,
                                             query_layers,queries_hit_triggers,&eligible))
            return 0;
        any |= eligible;
    }
    *empty = !any;
    return 1;
}
