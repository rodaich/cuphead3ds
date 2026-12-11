#ifndef CUPHEAD_BOOT_PREFAB_CANVAS_H
#define CUPHEAD_BOOT_PREFAB_CANVAS_H
#include "cuphead_unity_scene_view_state.h"

typedef struct { uint32_t component_index; CupCanvasGroupAuthored state; } CupBootCanvasGroupRow;
/* Private data in original authored component order, not layout/render output. */
extern const CupBootCanvasGroupRow cup_boot_prefab_canvas_groups[];
extern const uint32_t cup_boot_prefab_canvas_group_count;
extern const uint32_t cup_boot_prefab_canvas_renderer_slots[];
extern const uint32_t cup_boot_prefab_canvas_renderer_count;
typedef struct {
    const CupBootCanvasGroupRow *groups;
    uint32_t group_count;
    const uint32_t *renderer_slots;
    uint32_t renderer_count;
} CupBootCanvasCatalog;
/* Signed serialized scalars use their complete sign-extended words.
 * camera_index is a scoped Camera slot in the clone, or UINT32_MAX for null. */
typedef struct {
    uint32_t component_index, camera_index;
    uint32_t enabled, pixel_perfect, receives_events, override_sorting, override_pixel_perfect;
    uint32_t render_mode, additional_shader_channels, sorting_layer_id, sorting_order, target_display;
    uint32_t plane_distance_bits, sorting_bucket_normalized_size_bits;
} CupBootCanvasViewRow;
extern const CupBootCanvasViewRow cup_boot_prefab_canvas_views[];
extern const uint32_t cup_boot_prefab_canvas_view_count;
#endif
