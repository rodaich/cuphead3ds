#ifndef CUPHEAD_UNITY_PHYSICS_STATE_H
#define CUPHEAD_UNITY_PHYSICS_STATE_H

#include <stdint.h>
#define CUP_NATIVE_BOX_COLLIDER_2D UINT32_C(0x02fffffc)
#define CUP_NATIVE_RIGIDBODY_2D UINT32_C(0x02fffff7)

typedef struct {
    uint32_t size_xy[2], is_trigger;
} CupBoxCollider2DState;

typedef struct {
    uint32_t gravity_scale, drag, angular_drag, is_kinematic;
} CupRigidbody2DState;

/* This owns a scope-checked record of Unity property writes, not a solver;
 * values are unknown until the corresponding original calls initialize them. */
unsigned char *cup_u_add_box_collider_2d(unsigned char *owner);
unsigned char *cup_u_add_rigidbody_2d(unsigned char *owner);
int cup_u_set_box_collider_size(unsigned char *box, const uint32_t size_xy[2]);
int cup_u_set_box_collider_trigger(unsigned char *box, uint32_t trigger);
int cup_u_read_box_collider_state(const unsigned char *box, CupBoxCollider2DState *state);
int cup_u_set_rigidbody_gravity_scale(unsigned char *body, uint32_t bits);
int cup_u_set_rigidbody_drag(unsigned char *body, uint32_t bits);
int cup_u_set_rigidbody_angular_drag(unsigned char *body, uint32_t bits);
int cup_u_set_rigidbody_kinematic(unsigned char *body, uint32_t value);
int cup_u_read_rigidbody_state(const unsigned char *body, CupRigidbody2DState *state);
#endif
