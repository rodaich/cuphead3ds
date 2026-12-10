#ifndef CUPHEAD_ROOT_PACK_SOURCE_H
#define CUPHEAD_ROOT_PACK_SOURCE_H
#include <stdint.h>
#include "cuphead_scene_destination_world.h"
#include "cuphead_level_stats_event.h"

typedef struct {
    uint32_t root_count, owner_count, component_count;
} CupRootPackStructureInfo;

/* Supplied only by the private source unit generated from the verified
 * installation. Components and their owners correspond to the private
 * SceneForestBatch, not to Unity's scene-wide query or callback order. */
extern const CupRootPackStructureInfo cup_root_pack_source_info;
extern const CupSceneForestContract cup_root_pack_forest_contract;
/* Null unless both typed inherited event fields match the original forest.
 * This describes layout only; it does not identify a live Level.Current. */
extern const CupLevelStatsPayload *const cup_root_pack_level_stats_payload;

/* Structure, authored names and same-forest fixups only. This does not
 * restore other authored state, admit a scene, or run lifecycle methods.
 * Caller output buffers must be exclusive and exactly sized. */
int cup_root_pack_materialize_structure(uint32_t generation,
    unsigned char **owners, uint32_t owner_count,
    unsigned char **components, uint32_t component_count);
#endif
