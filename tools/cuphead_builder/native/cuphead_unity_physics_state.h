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
/* Source-authoritative separate Unity activation bits. Do not infer defaults
 * from allocation, a Collider2D trigger flag, or the owning GameObject. */
int cup_u_publish_box_collider_enabled(unsigned char *box, uint32_t enabled);
int cup_u_publish_rigidbody_simulated(unsigned char *body, uint32_t simulated);
/* Eligibility stage for the proven unbounded legacy BoxCast overloads. Use only
 * with the dynamically created boundary box/rigidbody and their actual
 * same-owner plain Transform; other attached-body topologies aren't inferred.
 * 'passes' is 1/0 for eligible/excluded, unchanged on unknown/refusal.
 * Does not decide geometric intersection, initial-overlap policy, or ranking. */
int cup_u_filter_owned_boundary_box(const unsigned char *box, const unsigned char *body,
                                     const unsigned char *transform, uint32_t layer_mask,
                                     uint32_t queries_hit_triggers, uint32_t *passes);
typedef struct {
    const unsigned char *box, *body, *transform;
} CupOwnedBoundaryBox;

/* Source-observed shape parameters, separate from the original size writes.
 * Native creation does not imply a known offset or edge radius. */
int cup_u_publish_box_collider_geometry(unsigned char *box, const uint32_t offset_xy[2],
                                        uint32_t edge_radius);
/* Narrow Collider2D.get_offset bridge for the proven BoxCollider2D
 * receiver. Geometry must already be authenticated and published; no
 * defaults, transform compensation, or other collider shapes. */
int cup_u_read_verified_box_collider_offset(const unsigned char *box,uint32_t out[2]);
typedef struct {
    double min_xy[2], max_xy[2];
} CupBoundaryInterval2D;
/* Derive the planar interval of a sharp box with an authoritative identity
 * world basis and a same-owner plain Transform. Refuse other bases, shape
 * radii or incomplete state without changing out. This is a geometry input
 * to a solver, not Unity query eligibility or a hit/contact result. */
int cup_u_read_aligned_boundary_interval(const unsigned char *box,
                                         const unsigned char *transform,
                                         CupBoundaryInterval2D *out);

/* Prove no eligible shapes only in a caller-verified, complete boundary-only
 * layer domain. Call with a current authoritative enumeration, not the
 * serialized scene alone or a stale snapshot. Excluded shapes are genuine
 * misses; if any shape is eligible, geometry is still required. Does not
 * fabricate contact points, choose between hits or answer uncovered layers. */
int cup_u_confirm_empty_boundary_cast(const CupOwnedBoundaryBox *boxes, uint32_t count,
                                       uint32_t completely_enumerated_layers, uint32_t query_layers,
                                       uint32_t queries_hit_triggers, uint32_t *empty);
#endif
