#ifndef CUPHEAD_STAGE_SPRITE_RENDERER_H
#define CUPHEAD_STAGE_SPRITE_RENDERER_H

#include "cuphead_unity_sprite_links.h"
#include "cuphead_unity_sprite_state.h"

/* Publish the authored static renderer row once, on its already registered
 * owner. expected is the verified source identity from the scene forest;
 * resolver supplies preloaded same-generation asset identities and must be
 * synchronous, read-only and nonreentrant. No native atlas UV, texture
 * upload, material instancing, shader state, lifecycle, or draw is implied. */
int cup_u_stage_publish_renderer(uint32_t generation,
    const unsigned char *owner,unsigned char *renderer,CupRenderObjectKey expected,
    const CupSpriteAuthoredLinks *,const CupSpriteRendererAppearance *,
    CupResolveRenderAsset,void *context,CupBoundSpriteLinks *out);

#endif
