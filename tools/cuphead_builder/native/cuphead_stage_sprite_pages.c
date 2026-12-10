#include "cuphead_stage_sprite_pages.h"
#include "cuphead_object_arena.h"

static bool same(CupRenderObjectKey a,CupRenderObjectKey b)
{
    return a.file==b.file && a.path_lo==b.path_lo && a.path_hi==b.path_hi;
}

bool cup_u_acquire_stage_sprite_page(const CupStageSpritePageRoute *route,const CupBoundSpriteLinks *links,
    const unsigned char *renderer,const unsigned char *current_sprite,uint32_t plane,
    uint32_t page,CupPicaPageCache *cache,CupPicaPageTicket *out)
{
    const uint32_t generation=cup_rt_generation();
    const unsigned char *authored_sprite=0;
    CupRenderObjectKey renderer_key,sprite_key;
    uint32_t count;
    if (!generation || !route || !out || page>=256u || !current_sprite ||
        (plane!=CUP_STAGE_SPRITE_COLOR && plane!=CUP_STAGE_SPRITE_ALPHA) ||
        !cup_u_read_renderer_source(links,renderer,&renderer_key) || !same(renderer_key,route->renderer) ||
        !cup_u_read_sprite_link(links,renderer,&authored_sprite,&count) || authored_sprite!=current_sprite ||
        !cup_u_read_render_asset_key(current_sprite,CUP_U_SPRITE_ASSET,&sprite_key) ||
        !same(sprite_key,route->sprite))
        return false;
    const CupRenderObjectKey tex=plane==CUP_STAGE_SPRITE_ALPHA ? route->alpha : route->color;
    if (!tex.file || !(tex.path_lo||tex.path_hi)) return false;
    const CupPicaPageKey key={tex.file,tex.path_lo,tex.path_hi,page};
    CupPicaPageTicket ticket;
    if (!cup_pica_pages_acquire(cache,generation,key,&ticket) || generation!=cup_rt_generation() ||
        !cup_u_read_renderer_source(links,renderer,&renderer_key) || !same(renderer_key,route->renderer) ||
        !cup_u_read_sprite_link(links,renderer,&authored_sprite,&count) || authored_sprite!=current_sprite)
        return false;
    *out=ticket;
    return true;
}
