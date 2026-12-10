#ifndef CUPHEAD_STAGE_SPRITE_PAGES_H
#define CUPHEAD_STAGE_SPRITE_PAGES_H

#include "cuphead_unity_sprite_links.h"
#include "cuphead_pica_page_residency.h"

/* Private source-verified catalog; renderer and sprite use exact stage asset
 * namespace; color/alpha use the independently scoped page archive namespace.
 * All-zero texture key means no authored plane, never a fallback. */
typedef struct {
    CupRenderObjectKey renderer,sprite;
    CupRenderObjectKey color,alpha;
} CupStageSpritePageRoute;

enum { CUP_STAGE_SPRITE_COLOR=1, CUP_STAGE_SPRITE_ALPHA=2 };

/* Caller chooses an exact archive page using separately verified UV + page
 * geometry. Caller obtains actual currently bound live sprite identity from
 * renderer state, not a guessed default. Refuse route mismatches before any
 * residency request. A rejected call leaves *out unchanged. Successful page
 * ticket is current frame only; it does not authorize a sampler/draw. */
bool cup_u_acquire_stage_sprite_page(const CupStageSpritePageRoute *,const CupBoundSpriteLinks *,
    const unsigned char *renderer,const unsigned char *current_sprite,uint32_t plane,
    uint32_t page,CupPicaPageCache *,CupPicaPageTicket *out);
#endif
