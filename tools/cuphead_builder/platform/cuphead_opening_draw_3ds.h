#ifndef CUPHEAD_OPENING_DRAW_3DS_H
#define CUPHEAD_OPENING_DRAW_3DS_H
#include "cuphead_opening_offscreen_3ds.h"
#include "cuphead_original_device_boot.h"
#include "cuphead_opening_pages_3ds.h"
#include "cuphead_opening_scanout.h"
#include "cuphead_pica_tex_citro3d.h"

typedef struct {
    const CupSpriteOrthoProjection *projection;
    const CupOpeningPageMeshRow *mesh;
    const CupStageSpritePageRoute *route;
} CupOpeningDrawRow3ds;

enum { CUP_OPENING_CLEAR_ONLY_VERIFIED=1u };

typedef struct {
    const CupOpeningDrawRow3ds *rows;
    uint32_t count,aspect_binary32;
    uint32_t clear_color,clear_depth_stencil; /* verified Citro3D packed words */
    uint32_t clear_only; /* explicit admission; missing rows are not an empty camera pass */
} CupOpeningDrawPlan3ds;

typedef struct {
    void *context;
    /* Observe the complete original ordered draws for this exact active
     * camera. Must certify full viewport, full color/depth/stencil clear,
     * supported one-plane sprite geometry and material-only submission.
     * An independently verified original clear-only pass sets clear_only
     * and leaves rows, count and aspect zero. An empty scene census or missing
     * draw inventory is not such proof. Preserve clear words exactly.
     * Canvas, overlays, other draw modes or guessed values are not allowed.
     * Row records and GPU inputs remain immutable through this callback. */
    int (*capture)(void *,const CupOpeningCameraComponents *,uint32_t,uint32_t,uint32_t,uint32_t,
                   CupOpeningDrawPlan3ds *);
    CupOpeningSpriteAuthority authorize;
    CupPicaSpriteDrawOps pipeline;
} CupOpeningDrawOps3ds;

typedef struct CupOpeningDraw3ds {
    const struct CupOpeningDraw3ds *owner;
    CupOriginalDeviceBoot *boot;
    CupOpeningOffscreen3ds *offscreen;
    CupPicaPageCache *pages;
    CupOpeningPages3ds *bank;
    const CupOpeningPageCatalog *catalog;
    const CupOpeningPageMeshCatalog *meshes;
    CupPicaSpriteVertex *scratch;
    uint32_t scratch_capacity;
    CupOpeningDrawOps3ds ops;
    CupPicaSpriteFrame render;
    CupPicaCitro3dGate texture_gate;
    uint8_t busy,capturing;
} CupOpeningDraw3ds;

/* Cache and scratch are exclusive to this compositor during draw. The
 * provider explicitly acknowledges sealed cache frames after a real fence;
 * this unit never assumes GPU completion. */
int cup_opening_draw_3ds_bind(CupOpeningDraw3ds *,CupOriginalDeviceBoot *,CupOpeningOffscreen3ds *,
    CupPicaPageCache *,CupPicaSpriteVertex *,uint32_t,const CupOpeningDrawOps3ds *);
/* Before scene 0 opens, pin the compiled private inventories to this draw
 * owner. An empty catalog needs no bank but still requires live clear proof. */
int cup_opening_draw_3ds_bind_source(CupOpeningDraw3ds *,CupOpeningPages3ds *,
    const CupOpeningPageCatalog *,const CupOpeningPageMeshCatalog *);
int cup_opening_draw_3ds_has_source(const CupOpeningDraw3ds *);
/* Original SDK provider entry. Uses the privately linked page/mesh
 * inventories and only the builder's fixed SD archive path. On an empty
 * catalog there is no file or texture bank. Exclusive renderer: these pages
 * may only bind through this adapter. Keep draw/bank alive through retirement. */
#ifdef __3DS__
int cup_original_opening_draw_3ds_mount(CupOpeningDraw3ds *,CupOriginalDeviceBoot *,
    CupOpeningOffscreen3ds *,CupOpeningPages3ds *,size_t max_scratch,size_t texture_budget,
    CupPicaSpriteVertex *,uint32_t,const CupOpeningDrawOps3ds *);
#endif
/* Gate used only by this compositor's real bank. Prior GPU completion
 * comes from the cache's offscreen-fenced acknowledgement, never CPU unbind. */
bool cup_opening_draw_3ds_page_permit(void *,const void *,CupPicaTextureUse);
/* In the live capture callback, resolve its observed renderer and material
 * slot to unique mounted rows using current managed handles. Caller still
 * owns the original projection, order and render-state attestation. No
 * successful lookup outside capture and no change to out on failure. */
int cup_opening_draw_3ds_resolve_row(CupOpeningDraw3ds *,const CupOpeningCameraComponents *,
    uint32_t generation,uint32_t epoch,uint32_t frame,uint32_t revision,
    const CupSpriteOrthoProjection *,uint32_t material_ordinal,CupOpeningDrawRow3ds *);
/* Provider convenience path: capture current camera/renderer state and
 * resolve the same ordered observed draw to its private catalog row. Outputs
 * are distinct, exclusive caller storage and retained through submission.
 * This does not attest draw order, material state, or the matrix source. */
int cup_opening_draw_3ds_capture_row(CupOpeningDraw3ds *,const CupOpeningCameraComponents *,
    uint32_t generation,uint32_t epoch,uint32_t frame,uint32_t revision,
    const unsigned char *camera_transform,const unsigned char *renderer,
    const unsigned char *renderer_transform,uint32_t aspect_binary32,
    const uint32_t (*observed_local_to_world)[4],uint32_t material_ordinal,
    CupSpriteOrthoProjection *,CupOpeningDrawRow3ds *);

typedef struct {
    const unsigned char *renderer,*transform;
    uint32_t material_ordinal;
    uint32_t local_to_world[3][4];
} CupOpeningObservedDraw3ds;
typedef struct {
    const unsigned char *camera,*camera_transform;
    uint32_t generation,epoch,frame,revision,aspect_binary32;
    /* Already quantized, linear final bytes witnessed for this pass.
     * The independently verified native depth endpoint is not inferred
     * from D3D observations. Stencil is compared and supplied separately. */
    uint8_t clear_rgba8[4];
    uint32_t clear_native_depth; /* CUP_OPENING_D24_NATIVE_* */
    uint8_t clear_stencil;
    uint32_t clear_only;
    const CupOpeningObservedDraw3ds *draws;
    uint32_t count;
} CupOpeningObservedPass3ds;

/* Lower an already attested, complete observed pass while capture is active.
 * The provider certifies that the ordered records cover the entire original
 * camera pass, with supported viewport, clear, materials and matrices.
 * This bridge does not infer a missing/zero draw list is a clear pass.
 * On failure the GPU plan is untouched; scratch may be partially written. */
int cup_opening_draw_3ds_capture_batch(CupOpeningDraw3ds *,const CupOpeningCameraComponents *,
    const CupOpeningObservedPass3ds *,CupSpriteOrthoProjection *,CupOpeningDrawRow3ds *,
    uint32_t capacity,CupOpeningDrawPlan3ds *);

/* Actual draw callback for cup_opening_offscreen_3ds_render. Only submits
 * inside the already begun frame; errors never authorize presentation. */
int cup_opening_draw_3ds_render(void *,const CupOpeningCameraComponents *);
/* Only after this frame's exclusive offscreen pass returns. Refuse work
 * without the same GPU fence and retire a sealed frame even if its image
 * was rejected. Clear-only frames may have no borrowed textures. */
/* Shutdown retry for the last submitted frame if synchronous readback
 * failed before the fence. A fully retired opening can be released after
 * the title advances. Never presents a rejected image. */
int cup_opening_draw_3ds_drain(CupOpeningDraw3ds *);
int cup_opening_draw_3ds_settle(void *,uint32_t generation,uint32_t frame);
#endif
