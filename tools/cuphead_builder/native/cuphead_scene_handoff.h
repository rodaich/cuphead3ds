#ifndef CUPHEAD_SCENE_HANDOFF_H
#define CUPHEAD_SCENE_HANDOFF_H
#include <stdint.h>

/* Emitted privately from original checked CLR + player BuildSettings. This is
 * an identity receipt, not an asynchronous handle or a load-complete signal. */
typedef struct {
    uint32_t level_enum, scene_enum, build_index;
    const uint16_t *scene_name;
    uint32_t name_units;
} CupVerifiedSceneHandoff;

/* Only the site's destination selection may use this provider; the original
 * intermediate async scene and iterator transitions are separate boundaries. */
int cup_u_resolve_original_scene_destination(const CupVerifiedSceneHandoff *authored,
    uint32_t site, uint32_t active_level, uint32_t requested_scene,
    const unsigned char *runtime_name, uint32_t *out_index);
#endif
