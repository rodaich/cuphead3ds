#ifndef CUPHEAD_SCENE_DESTINATION_WORLD_H
#define CUPHEAD_SCENE_DESTINATION_WORLD_H
#include "cuphead_scene_destination_async.h"
#include "cuphead_scene_membership.h"
#include "cuphead_prefab_materialize.h"

typedef struct {
    uint32_t generation, build_index, loader_handle;
    const CupSceneWorldRoot *roots;
    uint32_t root_count;
    CupSceneMembershipOrder order;
    void *order_context;
} CupMaterializedSceneWorld;

/* Loader-side bridge: call after native object materialization and before
 * its async handle may report isDone. The trusted materializer owns the
 * payload, its build index and complete root/ordering receipt. Refuse an
 * unrelated original callsite, a destination mismatch or a stale receipt.
 * The existing async loop and asset counter still control doneLoading. */
int cup_scene_destination_publish_world(CupSceneDestinationAsync *op,
    const CupMaterializedSceneWorld *world);

/* Read-only shape emitted from the separately checked original scene plan.
 * Authored DontSave flags and Unity query order are not inferred from IDs. */
typedef struct {
    uint32_t build_index,root_count,owner_count,component_count;
    const CupPrefabOwnerSpec *owners;
    const CupPrefabComponentSpec *components;
} CupSceneForestContract;

typedef struct {
    uint32_t generation,loader_handle,owner_count,component_count;
    unsigned char *const *owners;
    unsigned char *const *components;
    const uint8_t *excluded_by_dontsave;
    CupSceneMembershipOrder order;
    void *order_context;
    const uint32_t *observed_root_slots; /* Unity root order, indexed into the grouped forest. */
    uint32_t observed_root_count;
} CupVerifiedSceneForestInstance;

/* After the original scene's required authored state and lifecycle have
 * been restored, verify the registered typed handles, owner slots and
 * parent links against the exact generated plan before world publication.
 * The instance provider owns authentic DontSave and encounter order. */
int cup_scene_destination_publish_forest(CupSceneDestinationAsync *,
    const CupSceneForestContract *,const CupVerifiedSceneForestInstance *);

/* Scene 0, before any async SceneLoader operation. The authored loader
 * still supplies complete state, DontSave flags, exact root order and a
 * Unity encounter-order provider. Return the admitted active receiver only;
 * no Awake, Start, or resource callbacks are synthesized here. */
int cup_scene_boot_publish_forest(const CupSceneForestContract *,
    const CupVerifiedSceneForestInstance *,uint32_t receiver_index,unsigned char **receiver_out);
#endif
