#ifndef CUPHEAD_BOOT_PREFAB_SPATIAL_H
#define CUPHEAD_BOOT_PREFAB_SPATIAL_H
#include "cuphead_unity_objects.h"

/* Original resource prefab, parent-first and authored child/component order.
 * Root has UINT32_MAX parent, transform slot is local to its owner.
 * Rect rows preserve serialized anchors, pivot and size, not resolved layouts. */
typedef struct {
    uint32_t parent,transform_slot,active,layer,tag,name_offset,name_length,is_rect;
    CupTransformPoseWords local_pose;
    uint32_t rect[5][2];
} CupBootPrefabSpatial;

extern const uint16_t cup_boot_prefab_names[];
extern const uint32_t cup_boot_prefab_name_count;
extern const CupBootPrefabSpatial cup_boot_prefab_spatial[];
extern const uint32_t cup_boot_prefab_spatial_count;
#endif
