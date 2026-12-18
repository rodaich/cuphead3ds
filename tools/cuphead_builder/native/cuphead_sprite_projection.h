#ifndef CUPHEAD_SPRITE_PROJECTION_H
#define CUPHEAD_SPRITE_PROJECTION_H

#include "cuphead_unity_objects.h"
#include "cuphead_pica_sprite_draw.h"
#include "cuphead_stage_sprite_pages.h"
#include "cuphead_unity_scene_view_state.h"

#define CUP_SPRITE_PROJECT_LIMIT 768u

/* Supplied only by a renderer/scene provider that independently verified the
 * source matrices and the intended GPU viewport and clip-space convention.
 * Camera/Transform reads alone cannot establish matrix, aspect, row origin,
 * negative Z, depth range, handedness, or parent-induced sprite shear.
 *
 * Three row-major affine rows for each matrix. Both implicit last rows are
 * exactly (0,0,0,1); perspective and reflection guessed from TRS are out.
 * Snapshots bind matrices to the actual camera/sprite owners and frame.
 */
typedef struct {
    uint32_t generation, width, height;
    uint64_t frame;
    const unsigned char *camera,*camera_transform,*renderer,*renderer_transform;
    CupCameraAuthoredState camera_state;
    CupTransformPoseWords camera_pose,renderer_pose;
    uint32_t sprite_local_to_world[3][4];
    uint32_t world_to_gpu_clip[3][4];
} CupSpriteOrthoProjection;

/* Local sprite XYZ words are supplied by the verified mesh/geometry provider.
 * The caller supplies non-overlapping projection, vertex and output storage.
 * Returns orthographic clip vectors with w=1, or refuses without publishing
 * any outputs. No implicit culling beyond authored layer/enable selection,
 * texture/UV work, sprite ordered submission, or hardware drawing. */
int cup_u_project_orthographic_sprite(const CupSpriteOrthoProjection *,uint32_t width,uint32_t height,
    uint64_t frame,const uint32_t (*local_xyz)[3],uint32_t count,float (*clip)[4]);

/* Capture native scene state for an observed opening draw. The caller
 * supplies the actual transform handles and renderer matrix from that draw,
 * and must independently attest the stock camera/viewport and matrix identity.
 * No inferred local-to-world matrix or generic world-to-clip snapshot. */
int cup_u_capture_opening_sprite_projection(uint32_t generation,uint64_t frame,
    const unsigned char *camera,const unsigned char *camera_transform,
    const unsigned char *renderer,const unsigned char *renderer_transform,
    uint32_t aspect_binary32,const uint32_t (*observed_local_to_world)[4],
    CupSpriteOrthoProjection *);

typedef struct {
    uint32_t uv[2],rgba[4];
} CupOpeningSpriteAttributes;

/* Construct the PICA vertex buffer for an actual live SpriteRenderer on the
 * stock opening camera. Use the observed sprite local-to-world matrix,
 * including authored flip/shear, not a reconstruction from lossyScale.
 * Ignore world_to_gpu_clip in the snapshot: use the validated tilted camera
 * projection. Supply verified final page UVs and vertex colors. The owner
 * still proves stock camera/viewport, scene membership, texture/material
 * pairing, and submission order. All storage must be disjoint. */
int cup_u_pack_opening_sprite_vertices(const CupSpriteOrthoProjection *,uint64_t frame,
    uint32_t aspect_binary32,const uint32_t (*xyz)[3],const CupOpeningSpriteAttributes *,
    uint32_t count,CupPicaSpriteVertex *);

typedef struct {
    CupRenderObjectKey renderer,sprite,material;
    CupPicaPageKey page;
    const uint32_t (*xyz)[3];
    const uint32_t (*uv)[2];
    const uint16_t *indices;
    uint32_t vertices,index_count;
} CupOpeningPageMesh;

typedef struct {
    CupOpeningPageMesh mesh;
    uint32_t material_ordinal;
} CupOpeningPageMeshRow;

typedef struct {
    uint32_t count;
    const CupOpeningPageMeshRow *rows;
} CupOpeningPageMeshCatalog;

/* Defined only by the privately generated optional opening mesh unit.
 * This catalog identifies asset/material inputs, not frame draw order. */
extern const CupOpeningPageMeshCatalog cup_original_boot_page_meshes;
/* Optional separate unit, generated only from witnessed title data. */
extern const CupOpeningPageMeshCatalog cup_original_title_page_meshes;

/* Join one privately verified single-page mesh with current poses and exact
 * renderer tint. Only for a material independently verified to use this
 * direct vertex tint and a single color plane. Inputs, out and vertex
 * storage are disjoint; caller keeps the packet alive until submission.
 * Scene membership, material/sampler state and Unity order are authorized
 * again by the opening boot submitter inside the live camera draw. */
int cup_u_prepare_opening_sprite_packet(const CupSpriteOrthoProjection *,uint64_t frame,
    uint32_t aspect_binary32,const CupOpeningPageMesh *,const CupStageSpritePageRoute *,
    const CupBoundSpriteLinks *,uint32_t material_ordinal,uint32_t draw_order,
    CupPicaSpriteVertex *,uint32_t vertex_capacity,CupPicaSpriteDraw *);
/* Same typed single-plane packet, using the provider's exact orthographic
 * world-to-GPU matrix instead of the opening camera's stock projection. */
int cup_u_prepare_orthographic_sprite_packet(const CupSpriteOrthoProjection *,uint64_t frame,
    uint32_t width,uint32_t height,const CupOpeningPageMesh *,const CupStageSpritePageRoute *,
    const CupBoundSpriteLinks *,uint32_t material_ordinal,uint32_t draw_order,
    CupPicaSpriteVertex *,uint32_t vertex_capacity,CupPicaSpriteDraw *);
#endif
