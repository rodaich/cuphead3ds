#ifndef CUPHEAD_ORIGINAL_TITLE_LOADER_H
#define CUPHEAD_ORIGINAL_TITLE_LOADER_H

#include "cuphead_original_boot_session.h"
#include "cuphead_title_scene_source.h"
#include "cuphead_title_sprite_bindings.h"

#define CUP_TITLE_FOREST_LIMIT 256u
#define CUP_TITLE_RETIRE_PENDING 2

typedef struct {
    void *context;
    /* 1 = exact original title references and resource state installed,
     * 0 = not ready (retry next frame), -1 = terminal service failure.
     * Must not publish the scene or perform the boot world's lifecycle. */
    int (*hydrate)(void *,const CupVerifiedSceneForestInstance *);
    /* Execute original boot scene unload; preserve persistent objects.
     * 1 = complete; CUP_TITLE_RETIRE_PENDING = retry on next sampled frame
     * while a graphics/asset borrower is pending. Keep the prior world
     * epoch unchanged and never repeat destruction already performed.
     * All other results are terminal. */
    int (*retire_opening)(void *,uint32_t generation,uint32_t epoch);
    /* Run the real authored title lifecycle before any title frame. */
    int (*activate)(void *,const CupVerifiedSceneForestInstance *);
    /* Borrowed immutable scene ordering and DontSave disposition. Must
     * describe Unity encounter order, not the grouped materializer order. */
    const uint8_t *excluded_by_dontsave;
    const uint32_t *root_slots;
    uint32_t component_count,root_count;
    CupSceneMembershipOrder order;
    void *order_context;
    /* Persistent caller-owned link storage. After hydrate returns ready the
     * resolver must already know the original sprite/material handles. */
    CupBoundSpriteLinks *sprite_links;
    uint32_t sprite_capacity;
    CupResolveRenderAsset resolve_sprite_asset;
    void *sprite_asset_context;
} CupOriginalTitleLoaderServices;

typedef struct CupOriginalTitleLoader {
    const struct CupOriginalTitleLoader *owner;
    CupOriginalBootSession *boot;
    CupOriginalTitleLoaderServices services;
    CupVerifiedSceneForestInstance scene;
    CupTitleSpriteBindings sprites;
    unsigned char *owners[CUP_TITLE_FOREST_LIMIT],*components[CUP_TITLE_FOREST_LIMIT];
    uint32_t generation,epoch,queued_frame,last_frame,ticket;
    uint8_t phase,busy;
} CupOriginalTitleLoader;

typedef enum { CUP_TITLE_LOADER_FAIL=-1, CUP_TITLE_LOADER_WAIT=0,
               CUP_TITLE_LOADER_ACTIVE=1, CUP_TITLE_LOADER_REJECT=-2 } CupOriginalTitleLoadStep;

/* Bind before opening the boot session, with privately generated title
 * source linked strongly and all live materializer/lifecycle services set.
 * Keeps one pending Single request. No synthetic source is substituted. */
int cup_original_title_loader_bind(CupOriginalTitleLoader *,CupOriginalBootSession *,
    const CupOriginalTitleLoaderServices *,CupTitleSceneBackend *);
/* Run after the boot frame, starting on a later sampled frame than enqueue.
 * Does not render. Boot session draws only after an actual activation. */
CupOriginalTitleLoadStep cup_original_title_loader_step(CupOriginalTitleLoader *);

#endif
