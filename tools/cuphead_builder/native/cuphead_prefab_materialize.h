#ifndef CUPHEAD_PREFAB_MATERIALIZE_H
#define CUPHEAD_PREFAB_MATERIALIZE_H

#include "cuphead_unity_objects.h"

typedef struct {
    uint32_t payload_bytes, parent_owner_index, active_self, transform_kind, layer;
    CupTransformPoseWords local_pose;
} CupPrefabOwnerSpec;

typedef struct {
    uint32_t owner_index, exact_native_tag, payload_bytes;
} CupPrefabComponentSpec;

/* Prepare only already source-verified rows resolved by the trusted loader to
 * its exact native type IDs and production payload sizes. Owners are parent
 * first; components are in authored order, grouped by owner; each needs one
 * exact native Transform component. Outputs are exclusive caller buffers of
 * owner_count and component_count pointers; unchanged on rejection. No scene
 * admission, names, field fixups, or managed lifecycle are implied. */
int cup_u_materialize_prefab_structure(uint32_t expected_generation,
    const CupPrefabOwnerSpec *owners, uint32_t owner_count,
    const CupPrefabComponentSpec *components, uint32_t component_count,
    unsigned char **owner_handles, unsigned char **component_handles);

#endif
