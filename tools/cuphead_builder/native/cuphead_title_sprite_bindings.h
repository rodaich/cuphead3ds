#ifndef CUPHEAD_TITLE_SPRITE_BINDINGS_H
#define CUPHEAD_TITLE_SPRITE_BINDINGS_H

#include "cuphead_scene_destination_world.h"
#include "cuphead_stage_sprite_renderer.h"

typedef struct {
    uint32_t owner_slot,component_slot;
    CupSpriteAuthoredLinks source;
    CupSpriteRendererAppearance appearance;
} CupTitleSpriteRow;

typedef struct {
    uint32_t owner_count,component_count,count;
    const CupTitleSpriteRow *rows;
} CupTitleSpriteCatalog;

/* The builder emits this catalog beside its original level1 materializer.
 * Rows use the same encoded source namespace as the title PICA page routes. */
extern const CupTitleSpriteCatalog cup_original_title_sprites;

typedef struct CupTitleSpriteBindings {
    const struct CupTitleSpriteBindings *owner;
    const CupTitleSpriteCatalog *catalog;
    CupBoundSpriteLinks *links;
    uint32_t generation,ticket,completed,scene_index;
    uint8_t busy,broken;
} CupTitleSpriteBindings;

/* Run during title hydration, before activation. Resolve returns non-null only for
 * preloaded same-generation asset handles. A refusal before publication leaves
 * every renderer untouched. No camera projection or GPU submission here. */
int cup_title_sprites_bind(CupTitleSpriteBindings *,const CupTitleSpriteCatalog *,
    const CupVerifiedSceneForestInstance *,const CupSceneForestContract *,
    CupBoundSpriteLinks *,uint32_t capacity,CupResolveRenderAsset,void *);
/* Exact production wrapper from the generated original title catalog. */
int cup_original_title_bind_sprites(CupTitleSpriteBindings *,const CupVerifiedSceneForestInstance *,
    CupBoundSpriteLinks *,uint32_t capacity,CupResolveRenderAsset,void *);
/* Same guarded hydration for scene 0 only. A verified scene without
 * SpriteRenderers may publish an empty catalog, never a synthetic row. */
extern const CupTitleSpriteCatalog cup_original_boot_sprites;
int cup_boot_sprites_bind(CupTitleSpriteBindings *,const CupTitleSpriteCatalog *,
    const CupVerifiedSceneForestInstance *,const CupSceneForestContract *,
    CupBoundSpriteLinks *,uint32_t capacity,CupResolveRenderAsset,void *);
int cup_original_boot_bind_sprites(CupTitleSpriteBindings *,const CupVerifiedSceneForestInstance *,
    CupBoundSpriteLinks *,uint32_t capacity,CupResolveRenderAsset,void *);
const CupBoundSpriteLinks *cup_boot_sprites_read(const CupTitleSpriteBindings *,const unsigned char *renderer);
const CupBoundSpriteLinks *cup_title_sprites_read(const CupTitleSpriteBindings *,
    uint32_t ticket,const unsigned char *renderer);

#endif
