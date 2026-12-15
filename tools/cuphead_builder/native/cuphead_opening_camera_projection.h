#ifndef CUPHEAD_OPENING_CAMERA_PROJECTION_H
#define CUPHEAD_OPENING_CAMERA_PROJECTION_H
#include "cuphead_unity_objects.h"
#include "cuphead_unity_scene_view_state.h"

typedef struct {
    float origin[3],right[3],up[3],forward[3];
    float half_width,half_height,near_clip,far_clip;
} CupOpeningOrthoProjection;

/* Stock symmetric orthographic projection for the 240x400 tilted target.
 * Supply authenticated live settings and a complete camera world pose.
 * Caller must establish live aspect, a full viewport, conventional depth,
 * and absence of custom view/projection matrices; no prefab fallback. */
int cup_opening_ortho_projection(const CupCameraAuthoredState *,
    const CupTransformPoseWords *,uint32_t aspect_binary32,CupOpeningOrthoProjection *);

/* World-space input to PICA clip position. Positive camera-local Z is
 * forward; near/far map to -1/0. Preserve out-of-range clip coordinates
 * for native clipping rather than moving offscreen vertices to an edge. */
int cup_opening_ortho_clip(const CupOpeningOrthoProjection *,const float world[3],float clip[4]);
#endif
