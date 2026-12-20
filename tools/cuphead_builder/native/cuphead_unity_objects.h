#ifndef CUPHEAD_UNITY_OBJECTS_H
#define CUPHEAD_UNITY_OBJECTS_H

#include <stdint.h>

/* Scene bootstrap supplies registered arena wrappers. To register a GameObject,
 * pass it as both arguments; register its components with that same owner. */
int cup_u_register(unsigned char *object, unsigned char *game_object);
int cup_u_finalize_destroy(unsigned char *object);
unsigned cup_u_equal(unsigned char *left, unsigned char *right);
unsigned char *cup_u_get_component(unsigned char *self, int (*accept)(uint32_t type));
/* Refuse an absent or ambiguous exact same-owner wrapper. Unlike GetComponent,
 * this does not claim the registry's encounter order is Unity's. */
unsigned char *cup_u_get_unique_exact_component(const unsigned char *self,uint32_t type);


/* Exact owner of a live registered Component, never an inferred scene object.
 * On refusal (including destroyed owner), *owner is unchanged. */
int cup_u_read_component_gameobject(const unsigned char *component, unsigned char **owner);
/* Exact linked LevelInit receiver and interned managed string only. */
int cup_u_set_player_controller_object_name(const unsigned char *receiver, const unsigned char *name);

/* The loader must attest the wrapper's exact original CLR inheritance and
 * serialized component role before enabling this primitive. No default is
 * synthesized; this records the real flag, not IMGUI dispatch or lifecycle. */
int cup_u_publish_monobehaviour_provenance(const unsigned char *receiver);
typedef struct {
    const unsigned char *component;
    uint32_t native_tag, enabled;
} CupAuthoredBehaviour;
/* Source-authenticated MonoBehaviour header state; not activeInHierarchy,
 * a callback schedule, or a set_enabled compatibility implementation. */
int cup_u_restore_authored_behaviour_batch(uint32_t,const CupAuthoredBehaviour *,uint32_t);
int cup_u_read_authored_behaviour_enabled(const unsigned char *,uint32_t *);
int cup_u_read_current_behaviour_enabled(const unsigned char *,uint32_t *);
/* Exact scoped script with known lifecycle methods only. The stored state
 * changes before its synchronous OnEnable/OnDisable when the owner is
 * active in hierarchy. This is not a GameObject activation implementation. */
typedef int (*CupBehaviourLifecycle)(void *,unsigned char *,uint32_t);
int cup_u_set_behaviour_enabled_scoped(unsigned char *,uint32_t,uint32_t,
                                      CupBehaviourLifecycle,void *);


int cup_u_set_monobehaviour_use_gui_layout(const unsigned char *receiver, uint32_t enabled);
int cup_u_read_monobehaviour_use_gui_layout(const unsigned char *receiver, uint32_t *out);
unsigned char *cup_u_get_transform(unsigned char *self, uint32_t transform_type);

/* The scene/trace adapter publishes authoritative world-space quaternion bits.
 * This registry does not compose parent rotations or guess an identity.
 * It preserves four binary32 words in Unity's x,y,z,w order. Changed
 * ancestor observations invalidate descendant world snapshots. */
int cup_u_publish_transform_rotation(const unsigned char *transform, uint32_t transform_type,
                                     const uint32_t world_xyzw[4]);
int cup_u_read_transform_rotation(const unsigned char *transform, uint32_t transform_type,
                                  uint32_t world_xyzw[4]);

/* The generic native Transform reference tag does not prove its subtype.
 * Accept exact subtype evidence only from a verified Unity object loader or
 * constructor. Provenance is immutable for the lifetime of that wrapper. */
enum { CUP_U_TRANSFORM_PLAIN = 1, CUP_U_TRANSFORM_RECT = 2 };
int cup_u_publish_transform_kind(const unsigned char *transform, uint32_t kind);
int cup_u_transform_is_plain(const unsigned char *transform);

/* Parent is known only after an authoritative scene or runtime update.
 * NULL parent means a verified root. Unpublished/inconsistent data is rejected. */
int cup_u_publish_transform_parent(const unsigned char *child, const unsigned char *parent,
                                   uint32_t transform_type);
int cup_u_read_transform_parent(const unsigned char *child, uint32_t transform_type, unsigned char **out);
unsigned char *cup_u_get_transform_parent(const unsigned char *child, uint32_t transform_type);

/* Publish one parent-first batch after registering its exact owner wrappers.
 * The array is read-only for the duration. Reject an invalid batch atomically.
 * Parent indices refer only to this batch; UINT32_MAX is the explicit root. */
typedef struct {
    const unsigned char *transform;
    uint32_t parent_index;
} CupTransformBoot;
int cup_u_publish_transform_hierarchy(const CupTransformBoot *rows, uint32_t count_rows,
                                      uint32_t transform_type);

/* Exact externally established world-space snapshot, not a Transform setter:
 * does not compute local TRS or propagate position to descendants. Changed
 * ancestor observations invalidate descendant world snapshots. */
int cup_u_publish_transform_world_position(const unsigned char *transform, uint32_t transform_type,
                                           const uint32_t world_xyz[3]);
int cup_u_read_transform_world_position(const unsigned char *transform, uint32_t transform_type,
                                        uint32_t world_xyz[3]);

typedef struct {
    uint32_t position[3], rotation[4], scale[3];
} CupTransformPoseWords;
/* Original RectTransform anchor min, anchor max, anchored position, size
 * delta, and pivot, all raw binary32 XY pairs. Not a calculated screen rect. */
typedef uint32_t CupRectAuthoredWords[5][2];
int cup_u_read_authored_rect(const unsigned char *transform,CupRectAuthoredWords *out);

/* Atomically publish a source-authoritative complete pose, no reconstructed TRS.
 * A separate world position or rotation update clears the complete pose warrant. */
int cup_u_publish_complete_world_pose(const unsigned char *transform, const CupTransformPoseWords *pose);
int cup_u_read_complete_world_pose(const unsigned char *transform, CupTransformPoseWords *pose);
int cup_u_read_verified_local_pose(const unsigned char *transform, CupTransformPoseWords *pose);

/* Exact state handling for a plain Transform with already verified local TRS.
 * Applying local scale preserves its local translation/rotation and expires
 * dependent world snapshots; engine propagation and callbacks are separate. */
int cup_u_read_transform_local_scale(const unsigned char *transform, uint32_t out_xyz[3]);
int cup_u_apply_known_transform_local_scale(const unsigned char *transform, const uint32_t xyz[3]);
/* Authoritative local coordinates only; invalidate stale world translation
 * and descendant projections, without inventing a world transform. */
int cup_u_apply_known_transform_local_position(const unsigned char *transform, const uint32_t xyz[3]);

/* Geometry-only worldPositionStays primitive for a verified plain, unparented leaf
 * and a destination whose entire current, authoritative basis is exact identity.
 * Commit hierarchy and local pose without altering any world pose bits. No
 * Unity callbacks, activation effects, or physics registration are dispatched.
 * Do not bind directly as the full Unity Transform.parent property implementation. */
int cup_u_reparent_leaf_into_identity(const unsigned char *child, const unsigned char *parent);
#define CUP_U_IDENTITY_SUBTREE_MAX_COMPONENTS 48u
int cup_u_reparent_subtree_into_identity(const unsigned char *child,const unsigned char *parent,
    const unsigned char *const *components,uint32_t component_count);

typedef struct {
    unsigned char *owner, *transform;
    uint32_t parent_owner_index, active_self, transform_kind, layer;
    const CupTransformPoseWords *authored_local_pose;
} CupPrefabOwnerBoot;

typedef struct {
    unsigned char *component;
    uint32_t owner_index;
} CupPrefabComponentBoot;

/* Register a fully preallocated, verified prefab graph as one structural
 * publication. Exactly one root, parent-first rows, component order exactly
 * as provided by the trusted installer; all wrappers must be fresh in this
 * registry. A rejected batch has no registered effects. This does not allocate,
 * read/render assets, fix serialized references or execute Unity lifecycle. */
/* Same checked registration, but with an exact authored root count. */
int cup_u_register_scene_forest(const CupPrefabOwnerBoot *owners, uint32_t owner_count,
    const CupPrefabComponentBoot *components, uint32_t component_count, uint32_t expected_roots);
/* A private source loader has already interned every authored name. Names
 * join the same preflight/publication as their owner, or none are visible. */
int cup_u_register_scene_forest_with_names(const CupPrefabOwnerBoot *,uint32_t,
    const CupPrefabComponentBoot *,uint32_t,uint32_t,const unsigned char *const *);

int cup_u_register_scene_forest_with_rects(const CupPrefabOwnerBoot *,uint32_t,
    const CupPrefabComponentBoot *,uint32_t,uint32_t,const unsigned char *const *,
    const CupRectAuthoredWords *const *);
int cup_u_register_prefab_structure(const CupPrefabOwnerBoot *owners, uint32_t owner_count,
                                    const CupPrefabComponentBoot *components, uint32_t component_count);

/* Validate the exact unmodified structural-registration vectors. This
 * verifies native serialization order only, not Unity GetComponent order. */
int cup_u_match_registered_forest(uint32_t generation,unsigned char *const *owners,uint32_t owner_count,
    unsigned char *const *components,uint32_t component_count);

/* Publish a verified owner layer or execute an exact scoped set_layer call.
 * A live GameObject lacking an authoritative layer is not implicitly Default. */
int cup_u_set_gameobject_layer(const unsigned char *object, uint32_t layer);
int cup_u_read_gameobject_layer(const unsigned char *object, uint32_t *layer);

/* Publish a source-verified or engine-owned activeSelf value. No callbacks,
 * rendering/physics registration or GameObject.SetActive are performed here.
 * Effective activity requires an authoritative path and every owner's flag. */
int cup_u_publish_gameobject_active_self(const unsigned char *owner, uint32_t active);
int cup_u_read_gameobject_active_self(const unsigned char *owner, uint32_t *active);
int cup_u_read_transform_owner_active_in_hierarchy(const unsigned char *transform,
                                                    uint32_t transform_type, uint32_t *active);

typedef struct {
    const unsigned char *owner;
    uint32_t was_active_in_hierarchy;
    uint32_t next_active_in_hierarchy;
} CupActiveChange;

/* Preflight an activeSelf write against the complete registered tree. Changes
 * contain only effective state differences; a change to activeSelf under an
 * inactive parent can have zero rows. Order is registry order, not callback
 * order. Never mutates state, calls scripts, or adds/removes physics bodies.
 * On failure, including incomplete ancestry or insufficient capacity, outputs
 * are unchanged. Consume only before any mutation to the registry. */
int cup_u_plan_active_self(const unsigned char *owner, uint32_t transform_type, uint32_t next_self,
                           CupActiveChange *changes, uint32_t capacity, uint32_t *change_count);

int cup_u_is_registered_gameobject(const unsigned char *object, uint32_t type);
int cup_u_is_registered_component(const unsigned char *object, uint32_t type);
/* Exact registered component or tombstone from the current arena generation.
 * Requires its original canonical GameObject owner; neither entry need be live. */
/* Exact registered object (including a retained tombstone), with no
 * component or owning GameObject requirement. */
int cup_u_is_known_object(const unsigned char *object,uint32_t type);
int cup_u_is_known_component(const unsigned char *object, uint32_t type);
#endif
