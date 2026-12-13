#ifndef CUPHEAD_SCENE_MEMBERSHIP_H
#define CUPHEAD_SCENE_MEMBERSHIP_H

#include "cuphead_scene_component_query.h"

typedef struct {
    unsigned char *component;
    const unsigned char *transform;
    uint32_t excluded_by_dontsave;
} CupSceneMembershipComponent;

/* Trusted compatibility provider. Return 1 plus an exact permutation of
 * candidate indices in authenticated Unity encounter order. Input storage
 * order is an implementation detail, never a default. No scene mutations:
 * provider and type predicate are synchronous and must be read-only.
 */
typedef int (*CupSceneMembershipOrder)(const CupSceneComponentRow *candidates,
    uint32_t count, uint32_t *permutation, void *context);

/* Single managed scene service. Reset by arena generation, not by a second
 * bind within the same generation. A null order provider permits admission
 * but no querying. The authoritative loader marks completeness separately.
 */
int cup_u_scene_membership_open(uint32_t generation, CupSceneMembershipOrder order, void *context);
int cup_u_scene_membership_set_complete(uint32_t generation, int complete);

/* Adopt one entire fresh registered instance, before callbacks; the trusted
 * loader supplies its complete component table, including one Transform for
 * each owner. Registry publication alone does not admit objects. Root must
 * have an authoritative null parent; every other owner must descend from it.
 * Any refusal leaves membership unchanged.
 */
int cup_u_scene_membership_admit(uint32_t generation, const unsigned char *root,
    const CupSceneMembershipComponent *components, uint32_t count);
typedef struct {
    const unsigned char *root;
    const CupSceneMembershipComponent *components;
    uint32_t count;
} CupSceneWorldRoot;

/* The loader may publish an entire initial destination scene in one step
 * after all roots have been materialized and registered. Requires a fresh
 * membership generation, the complete authored component inventory and its
 * Unity encounter-order provider. This does not allocate objects, replace
 * an active/intermediate world, or imply SceneManager.isDone. A failure
 * changes neither the existing membership nor its completeness. */
int cup_u_scene_membership_publish_world(uint32_t generation,
    const CupSceneWorldRoot *roots, uint32_t root_count,
    CupSceneMembershipOrder order, void *context);

/* Bind the root GameObject passed to a verified original DontDestroyOnLoad
 * call. No reparenting or synthetic creation: it must already be in the
 * tracked world. The active scene root list itself remains scene-scoped. */
int cup_u_scene_membership_mark_persistent(uint32_t generation,const unsigned char *game_object);
int cup_u_scene_membership_is_persistent(uint32_t generation,unsigned char *game_object);

/* Versioned same-arena handoff. New world roots are the original active scene
 * in its authored order. Previously marked roots persist in the separate
 * DontDestroy scope; all other old members must already be genuine registry
 * tombstones after the original unload lifecycle. No object is destroyed by
 * this API, and rejection leaves the membership and revision unchanged. */
/* Revision changes for in-scene membership edits. Epoch identifies a
 * published active scene within one arena and advances only on replacement.
 * Both are zero before a world exists or for a noncurrent arena. */
uint32_t cup_u_scene_membership_world_revision(uint32_t generation);
uint32_t cup_u_scene_membership_world_epoch(uint32_t generation);
int cup_u_scene_membership_replace_world(uint32_t generation,uint32_t revision,
    const CupSceneWorldRoot *roots,uint32_t root_count,CupSceneMembershipOrder order,void *context);

/* Copy GameObject handles in the published original root order. While a
 * newly admitted root has no observed slot, no list is returned. Moving it
 * to the persistent scope or removing it preserves the remaining order.
 * Stale/incomplete state and a short caller buffer leave outputs intact. */
int cup_u_scene_membership_copy_roots(uint32_t generation, unsigned char **output,
    uint32_t capacity, uint32_t *count);

/* Exact SetParent(worldPositionStays=true) subset: already-active scene
 * leaf under a verified identity persistent root; atomically retargets its
 * membership too so scene replacement does not destroy the new child.
 * A leaf already in DontDestroyOnLoad stops being a separate root. */
int cup_u_scene_reparent_leaf_to_persistent_identity(uint32_t generation,
    const unsigned char *child,const unsigned char *parent);

/* Identity-parent subset with the complete bounded native+scene subtree.
 * Retains descendants' exact local values and existing world cache state. */
int cup_u_scene_reparent_subtree_to_persistent_identity(uint32_t generation,
    const unsigned char *child,const unsigned char *parent);

int cup_u_scene_membership_remove(uint32_t generation, const unsigned char *root);

/* Can bind this adapter directly with cup_u_bind_scene_enumerator(...,0).
 * Return complete only with both authoritative membership and encounter
 * order. No false empty result on missing/stale/inconsistent world state.
 */
int cup_u_scene_membership_enumerate(int (*accept_type)(uint32_t),
    const CupSceneComponentRow **rows, uint32_t *count, void *context);

/* Read-only exact membership and current rooted ancestry, without using
 * FindObjectsOfType ordering or its DontSave exclusion. */
int cup_u_scene_contains_live(uint32_t generation,const unsigned char *component,uint32_t type,
                              const unsigned char *transform);

#endif
