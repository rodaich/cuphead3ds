#ifndef CUPHEAD_BOOT_PREFAB_CANVAS_H
#define CUPHEAD_BOOT_PREFAB_CANVAS_H
#include "cuphead_unity_scene_view_state.h"

typedef struct { uint32_t component_index; CupCanvasGroupAuthored state; } CupBootCanvasGroupRow;
/* Private data in original authored component order, not layout/render output. */
extern const CupBootCanvasGroupRow cup_boot_prefab_canvas_groups[];
extern const uint32_t cup_boot_prefab_canvas_group_count;
extern const uint32_t cup_boot_prefab_canvas_renderer_slots[];
extern const uint32_t cup_boot_prefab_canvas_renderer_count;
#endif
