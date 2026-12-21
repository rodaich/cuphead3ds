#ifndef CUPHEAD_ORIGINAL_DEVICE_BOOT_H
#define CUPHEAD_ORIGINAL_DEVICE_BOOT_H
#include "cuphead_boot_scene_source.h"
#include "cuphead_opening_scene_frame.h"
#include "cuphead_original_title_loader.h"
#include "cuphead_title_preload_names.h"
#include "cuphead_title_sprite_bindings.h"
#include "cuphead_stage_sprite_pages.h"
#include "cuphead_pica_sprite_draw.h"
#include "cuphead_sprite_projection.h"
#include "cuphead_title_pica_session.h"
#include "cuphead_title_update.h"
#include "cuphead_3ds_rewired_digital.h"
#include "cuphead_unity_scene_view_state.h"

enum { CUP_DEVICE_BOOT_INPUT_DIGITAL=1, CUP_DEVICE_BOOT_INPUT_NO_REWIRED=2 };
typedef struct {
    const CupRewiredButtonProfile *profile;
    const Cup3dsDigitalAction *mapping;
    uint32_t count;
} CupDeviceBootDigitalInput;
typedef int (*CupDeviceBootSelectInput)(void *,const Cup3dsHidSample *,uint32_t phase,
    CupDeviceBootDigitalInput *);

typedef struct {
    void *context;
    /* Service an original playback request after scene activation. This
       callback must not run Unity lifecycle, render or change membership. */
    int (*tick)(void *,uint32_t generation,uint32_t epoch,uint32_t frame);
    /* 1 only when all outstanding audio buffers and files are retired. */
    int (*retire)(void *);
} CupDeviceTitleAudio;

typedef struct {
    CupBootStartPipelineServices pipeline;
    CupOriginalTitleLoaderServices title;
    /* Verify the original closed loader Awake has published the current
     * singleton and attached the matching authored database. The platform
     * owns names lookup; pipeline.preload.preload_names must remain null. */
    int (*preload_ready)(void *,uint32_t,const CupTitlePreloadCatalog *);
    /* Engine owns authentic opening held resources, exact ordering and
     * full authored state. prepare runs on the registered but unpublished
     * original forest. Input and draw are live engine services, not probes. */
    void *context;
    int (*prepare)(void *,const CupVerifiedSceneForestInstance *);
    int (*input)(void *,const Cup3dsHidSample *);
    /* Schedule eligible original opening Start calls after HID publication
     * and before the original boot coroutine/update phase. The provider
     * supplies the witnessed ordering and may have no eligible events. */
    int (*schedule_opening)(void *,uint32_t,uint32_t,uint32_t);
    void *schedule_opening_context; /* NULL retains the common frame context */
    /* Authenticates the live managed receiver and already-bound original
     * map (registered by cup_3ds_rewired_digital_bind) for this frame. No-Rewired is explicit, only before active title,
     * and must not publish a profile. The selector must not run scene code. */
    CupDeviceBootSelectInput select_input;
    /* Real scene-0 camera draw before the original effect has registered.
     * The owner must verify that the effect is not attached/enabled yet.
     * Query cup_original_device_boot_before_effect_camera for the exact
     * authored scene camera. No fallback once the effect is registered. */
    int (*draw_before_effect)(void *,uint32_t,uint32_t,uint32_t);
    void *draw_before_effect_context; /* NULL retains the common frame context */
    int (*draw_title)(void *,uint32_t,uint32_t,uint32_t);
    /* Run the title lifecycle in its witnessed order, with HID still
       installed. Must dispatch the scoped original StartScreen.Update
       before returning; only then may audio service and rendering run. */
    int (*schedule_title)(void *,uint32_t,uint32_t,uint32_t);
    CupTitleScreenServices title_screen;
    CupOpeningSceneFrameServices opening;
    /* Private scene-0 catalog hydrates before prepare and first Awake.
       Owner holds these asset handles and storage through the opening. */
    CupBoundSpriteLinks *opening_sprite_links;
    uint32_t opening_sprite_capacity;
    CupResolveRenderAsset opening_resolve_asset;
    void *opening_resolve_context;
    const uint8_t *excluded_by_dontsave;
    const uint32_t *root_slots;
    uint32_t component_count,root_count;
    CupSceneMembershipOrder order;
    void *order_context;
    /* Either all fields zero or a stable live owner and both callbacks.
       Retire before releasing any SDK or arena resources. */
    CupDeviceTitleAudio title_audio;
} CupOriginalDeviceBootServices;

typedef struct {
    uint64_t system_tick,elapsed_ticks;
} CupDeviceBootFrameTiming;

typedef struct CupOriginalDeviceBoot {
    const struct CupOriginalDeviceBoot *owner;
    CupOriginalBootSession session;
    CupBootStartPipeline pipeline;
    CupOriginalTitleLoader title;
    CupOpeningSceneFrame opening_frame;
    CupTitleSpriteBindings opening_sprites;
    CupOpeningSceneFrameServices opening_services;
    void *frame_context;
    int (*frame_input)(void *,const Cup3dsHidSample *);
    int (*schedule_opening)(void *,uint32_t,uint32_t,uint32_t);
    void *schedule_opening_context; /* NULL retains the common frame context */
    CupDeviceBootSelectInput select_input;
    int (*draw_before_effect)(void *,uint32_t,uint32_t,uint32_t);
    void *draw_before_effect_context; /* NULL retains the common frame context */
    int (*draw_title)(void *,uint32_t,uint32_t,uint32_t);
    /* Run the title lifecycle in its witnessed order, with HID still
       installed. Must dispatch the scoped original StartScreen.Update
       before returning; only then may audio service and rendering run. */
    int (*schedule_title)(void *,uint32_t,uint32_t,uint32_t);
    CupTitleScreenServices title_screen;
    CupTitlePreloadNames preload_names;
    CupStartPreload assets;
    int (*preload_ready)(void *,uint32_t,const CupTitlePreloadCatalog *);
    unsigned char *owners[CUP_TITLE_FOREST_LIMIT],*components[CUP_TITLE_FOREST_LIMIT];
    uint32_t generation,timing_frame,timing_epoch,before_effect_revision,opening_start_revision;
    CupDeviceBootFrameTiming timing;
    CupDeviceTitleAudio title_audio;
    uint8_t attempted,opening_drawing,opening_sprite_preparing,input_scope_busy,title_drawing,title_sprite_pass,title_update_scope,title_update_state;
} CupOriginalDeviceBoot;

/* Requires a fresh live arena plus already bound original resource services.
 * On a failed open, discard the arena/runtime. No fallback scene. */
int cup_original_device_boot_open(CupOriginalDeviceBoot *,const CupOriginalDeviceBootServices *);
int cup_original_device_boot_tick(CupOriginalDeviceBoot *,const Cup3dsHidSample *);
int cup_original_device_boot_load(CupOriginalDeviceBoot *);
/* Scoped to the pre-update opening scheduler, with the exact live arena,
 * world revision and frame. Never callable from draw or coroutine work. */
int cup_original_device_boot_opening_start_scope(const CupOriginalDeviceBoot *,
    uint32_t generation,uint32_t epoch,uint32_t frame);
/* Only from schedule_title, once per admitted frame. Uses the published
 * authored StartScreen, not a caller-supplied receiver; inactive or
 * disabled scripts are skipped according to Unity behaviour state. */
int cup_original_device_boot_update_title(CupOriginalDeviceBoot *,uint32_t,uint32_t,uint32_t);
/* Raw 3DS time for this admitted scene frame only, including from the original
 * coroutine clock callback. Does not convert to Unity Time.deltaTime. */
int cup_original_device_boot_read_frame_timing(const CupOriginalDeviceBoot *,
    uint32_t generation,uint32_t frame,CupDeviceBootFrameTiming *);
/* Borrow the unique Camera from the verified authored scene-0 forest,
 * only inside draw_before_effect and at its admitted scene revision.
 * The authored render policy is serialized source state only. The live
 * scalars are read from this Camera; neither is a live viewport, projection
 * matrix, cleared-pixel or draw-order observation. */
typedef struct {
    const unsigned char *camera,*owner,*transform;
    uint32_t revision;
    const CupOpeningCameraRenderAuthored *authored;
    CupCameraAuthoredState live_view;
} CupDeviceBeforeEffectCamera;
int cup_original_device_boot_before_effect_camera(const CupOriginalDeviceBoot *,
    uint32_t generation,uint32_t epoch,uint32_t frame,CupDeviceBeforeEffectCamera *);
/* Only the exact current scene-0 draw may borrow its SpriteRenderer links.
 * A catalog link is not a claim about a dynamically changed sprite/page. */
const CupBoundSpriteLinks *cup_original_device_boot_opening_sprite(const CupOriginalDeviceBoot *,
    uint32_t generation,uint32_t epoch,uint32_t frame,const unsigned char *renderer);
/* Only the active title draw may borrow the exact loaded renderer's links. */
const CupBoundSpriteLinks *cup_original_device_boot_title_sprite(const CupOriginalDeviceBoot *,
    uint32_t generation,uint32_t epoch,uint32_t frame,const unsigned char *renderer);
typedef bool (*CupOpeningSpriteAuthority)(void *,uint32_t generation,uint32_t epoch,
    uint32_t frame,uint32_t revision,const CupStageSpritePageRoute *,uint32_t page,
    const CupPicaSpriteDraw *);

/* Only inside the boot draw callback. The caller must authorize the exact
 * current camera, UVs, geometry, material/sampler, order and page. This
 * single-plane route refuses split alpha and leaves out untouched on failure.
 * Callbacks must be synchronous and read-only with respect to scene/draw state. */
bool cup_original_device_boot_prepare_sprite_page(CupOriginalDeviceBoot *,uint32_t generation,
    uint32_t epoch,uint32_t frame,const unsigned char *transform,const CupStageSpritePageRoute *,
    uint32_t page,const CupPicaSpriteDraw *,CupOpeningSpriteAuthority,void *,
    CupPicaPageCache *,CupPicaPageTicket *);
#if defined(__3DS__) || defined(CUPHEAD_PICA_SPRITE_HOST_TEST)
/* Inside an already active C3D pass, submit only the exact admitted page. */
bool cup_original_device_boot_submit_sprite(CupOriginalDeviceBoot *,uint32_t generation,
    uint32_t epoch,uint32_t frame,const unsigned char *transform,const CupStageSpritePageRoute *,
    uint32_t page,const CupPicaSpriteDraw *,CupOpeningSpriteAuthority,void *,
    CupPicaPageCache *,CupPicaSpriteFrame *);
/* Project authenticated page geometry, then issue the existing scoped
 * submission. Uses caller-owned vertex storage, not a per-draw arena. */
bool cup_original_device_boot_submit_opening_mesh(CupOriginalDeviceBoot *,
    uint32_t generation,uint32_t epoch,uint32_t frame,const CupSpriteOrthoProjection *,
    uint32_t aspect_binary32,const CupOpeningPageMesh *,const CupStageSpritePageRoute *,
    uint32_t material_ordinal,uint32_t draw_order,CupPicaSpriteVertex *,uint32_t vertex_capacity,
    CupOpeningSpriteAuthority,void *,CupPicaPageCache *,CupPicaSpriteFrame *);
#ifdef __3DS__
typedef struct {
    const CupSpriteOrthoProjection *view;
    const CupOpeningPageMeshRow *mesh;
} CupDeviceTitleSpriteDraw;

/* Within draw_title, issue a complete ordered batch for one witnessed camera
 * into an ALREADY active offscreen C3D frame. The provider supplies the exact
 * material, sampler, order and viewport authority; no fallback renderer.
 * The cache is sealed and texture unit zero detached even on a partial
 * refusal. The owner must drain the submitted frame, acknowledge its fence,
 * and discard the offscreen result if this call returns false. */
bool cup_original_device_boot_draw_title_sprites(CupOriginalDeviceBoot *,uint32_t generation,
    uint32_t epoch,uint32_t frame,CupTitlePicaSession *,CupPicaSpriteFrame *,
    const CupPicaSpriteDrawOps *,void *pipeline_context,uint32_t first_order,
    uint32_t width,uint32_t height,const CupDeviceTitleSpriteDraw *,uint32_t count,
    CupPicaSpriteVertex *,uint32_t capacity,CupTitlePicaDrawAuthority,void *);
#endif
#endif
#endif
