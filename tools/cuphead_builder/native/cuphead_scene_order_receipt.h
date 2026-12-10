#ifndef CUPHEAD_SCENE_ORDER_RECEIPT_H
#define CUPHEAD_SCENE_ORDER_RECEIPT_H
#include "cuphead_scene_membership.h"

/* Exact original query result transported to live registered handles by a
 * trusted source/runtime recorder. These arrays are not sorted by instance
 * IDs, scene order, serialized path or materialization order. */
typedef struct {
    const unsigned char *const *ordered_active;
    uint32_t count;
} CupObservedSceneQuery;

typedef struct {
    uint32_t generation,query_count;
    const CupObservedSceneQuery *queries;
} CupObservedSceneQueries;

/* CupSceneMembershipOrder adapter. An independently observed ordered active
 * set must match exactly. Current inactive/DontSave rows go last because
 * the original scoped query excludes them; they cannot influence order.
 * A missing, stale, conflicting, or incomplete observation refuses. */
int cup_scene_order_from_observations(const CupSceneComponentRow *,uint32_t,
    uint32_t *permutation,void *context);
#endif
