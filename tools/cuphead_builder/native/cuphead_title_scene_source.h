#ifndef CUPHEAD_TITLE_SCENE_SOURCE_H
#define CUPHEAD_TITLE_SCENE_SOURCE_H

#include "cuphead_scene_destination_world.h"

typedef struct {
    uint32_t root_count,owner_count,component_count;
} CupTitleSceneStructureInfo;

/* Generated privately from exact BuildSettings scene_title / level1.
 * These slots are grouped for allocation, not Unity lifecycle/query order. */
extern const CupTitleSceneStructureInfo cup_title_scene_source_info;
extern const CupSceneForestContract cup_title_scene_forest_contract;

/* Structure and supported authored fields only. Publication is separate and
 * requires complete native state, observed order and the admitted request. */
int cup_title_scene_materialize_structure(uint32_t generation,
    unsigned char **owners,uint32_t owner_count,
    unsigned char **components,uint32_t component_count);
#endif
