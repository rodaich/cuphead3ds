#ifndef CUPHEAD_ROOT_PACK_DRAW_H
#define CUPHEAD_ROOT_PACK_DRAW_H

#include "cuphead_pica_sprite_draw.h"
#include "cuphead_scene_destination_async.h"
#include "cuphead_stage_sprite_pages.h"

/* Original data provider guarantees exact final UV, projected clip positions,
 * vertex color, geometry order, chosen page, and original material/queue
 * state for this exact frame. It must be synchronous, read-only and
 * nonreentrant. A missing provider cannot submit a default render. */
typedef bool (*CupRootPackDrawAuthority)(void *,uint32_t generation,uint64_t frame,
    const CupStageSpritePageRoute *,uint32_t page,const CupPicaSpriteDraw *);

int cup_u_prepare_root_pack_draw(const CupSceneDestinationAsync *,const unsigned char *transform,
    const CupStageSpritePageRoute *,uint32_t page,const CupPicaSpriteDraw *,
    CupRootPackDrawAuthority,void *,CupPicaPageCache *,CupPicaPageTicket *out);

#ifdef __3DS__
/* Entry point for the exact observed single-plane packet. The caller must
 * already have begun a device and cache frame; this does not present it. */
bool cup_u_submit_root_pack_draw(const CupSceneDestinationAsync *,const unsigned char *transform,
    const CupStageSpritePageRoute *,uint32_t page,const CupPicaSpriteDraw *,
    CupRootPackDrawAuthority,void *,CupPicaPageCache *,CupPicaSpriteFrame *);
#endif
#endif
