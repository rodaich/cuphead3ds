#include "cuphead_root_pack_draw.h"
#include "cuphead_object_arena.h"
#include "cuphead_scene_membership.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_sprite_state.h"

static int busy;

static int renderable(const CupSceneDestinationAsync *op,uint32_t g,
    const unsigned char *transform,const CupPicaSpriteDraw *draw)
{
    CupSpriteRendererAppearance appearance;
    uint32_t active=0;
    const unsigned char *material=0;
    return cup_scene_destination_loaded(op,g,12) &&
        cup_u_scene_contains_live(g,draw->renderer,CUP_NATIVE_SPRITE_RENDERER,transform) &&
        cup_u_read_transform_owner_active_in_hierarchy(transform,CUP_NATIVE_TRANSFORM,&active) && active==1 &&
        cup_u_read_sprite_renderer_appearance(draw->renderer,&appearance) && appearance.enabled==1 &&
        cup_u_read_material_link(draw->links,draw->renderer,draw->material_ordinal,&material) &&
        material && material==draw->material;
}

int cup_u_prepare_root_pack_draw(const CupSceneDestinationAsync *op,const unsigned char *transform,
    const CupStageSpritePageRoute *route,uint32_t page,const CupPicaSpriteDraw *draw,
    CupRootPackDrawAuthority authority,void *ctx,CupPicaPageCache *cache,CupPicaPageTicket *out)
{
    const uint32_t g=cup_rt_generation();
    if (busy || !cache || cache->owner!=cache || !cache->open || cache->generation!=g || !out ||
        !draw || !draw->vertices || !draw->indices || !draw->vertex_count ||
        draw->vertex_count>CUP_PICA_SPRITE_MAX || !draw->index_count ||
        draw->index_count>CUP_PICA_SPRITE_MAX || draw->index_count%3 || draw->order==UINT32_MAX ||
        !authority || !route || route->alpha.file || route->alpha.path_lo || route->alpha.path_hi ||
        page>=256u || !renderable(op,g,transform,draw))
        return 0;
    for (size_t i=0;i<draw->index_count;++i)
        if (draw->indices[i]>=draw->vertex_count)
            return 0;
    const uint64_t frame=cache->issued;
    const uint32_t before=cup_rt_allocation_checkpoint();
    CupPicaPageTicket ticket;
    busy=1;
    const bool ready=authority(ctx,g,frame,route,page,draw) && before==cup_rt_allocation_checkpoint() &&
        frame==cache->issued && renderable(op,g,transform,draw) &&
        cup_u_acquire_stage_sprite_page(route,draw->links,draw->renderer,draw->sprite,CUP_STAGE_SPRITE_COLOR,
                                      page,cache,&ticket) && frame==ticket.frame &&
        renderable(op,g,transform,draw) && cup_pica_pages_ticket_slot(cache,&ticket);
    busy=0;
    if (!ready) return 0;
    *out=ticket;
    return 1;
}

#ifdef __3DS__
bool cup_u_submit_root_pack_draw(const CupSceneDestinationAsync *op,const unsigned char *transform,
    const CupStageSpritePageRoute *route,uint32_t page,const CupPicaSpriteDraw *draw,
    CupRootPackDrawAuthority authority,void *ctx,CupPicaPageCache *cache,CupPicaSpriteFrame *frame)
{
    CupPicaPageTicket ticket;
    return cup_u_prepare_root_pack_draw(op,transform,route,page,draw,authority,ctx,cache,&ticket)
        && cup_pica_sprite_submit_on_page(frame,draw,cache,&ticket);
}
#endif
