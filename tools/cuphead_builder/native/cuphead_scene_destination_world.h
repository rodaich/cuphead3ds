#ifndef CUPHEAD_SCENE_DESTINATION_WORLD_H
#define CUPHEAD_SCENE_DESTINATION_WORLD_H
#include "cuphead_scene_destination_async.h"
#include "cuphead_scene_membership.h"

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
int cup_scene_destination_publish_world(const CupSceneDestinationAsync *op,
    const CupMaterializedSceneWorld *world);

#endif
