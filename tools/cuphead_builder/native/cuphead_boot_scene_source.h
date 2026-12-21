#ifndef CUPHEAD_BOOT_SCENE_SOURCE_H
#define CUPHEAD_BOOT_SCENE_SOURCE_H

#include "cuphead_scene_destination_world.h"
#include "cuphead_opening_camera_forest.h"

typedef struct {
    uint32_t root_count, owner_count, component_count, receiver_component_index;
} CupBootSceneStructureInfo;

/* Private BuildSettings scene-0 source. The receiver index identifies the
 * original StartScene component in the materializer's component output.
 * Neither the forest order nor this index is a Unity callback schedule. */
extern const CupBootSceneStructureInfo cup_boot_scene_source_info;
extern const CupSceneForestContract cup_boot_scene_forest_contract;
typedef struct {
    uint32_t component_index;
    CupOpeningCameraRenderAuthored authored;
} CupBootCameraRenderSource;
extern const CupBootCameraRenderSource cup_boot_camera_render_source;
int cup_boot_scene_materialize_structure(uint32_t generation,
    unsigned char **owners, uint32_t owner_count,
    unsigned char **components, uint32_t component_count);

/* Publish the exact already-materialized scene and select the source
 * receiver. Resolved Unity state and ordering must be supplied by the caller. */
int cup_boot_scene_publish(const CupVerifiedSceneForestInstance *,unsigned char **receiver_out);

#endif
