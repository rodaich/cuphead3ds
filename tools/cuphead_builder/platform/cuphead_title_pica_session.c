#include "cuphead_title_pica_session.h"
#include "cuphead_object_arena.h"
#include "cuphead_scene_membership.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_sprite_state.h"

static bool equal(CupRenderObjectKey a,CupRenderObjectKey b)
{ return a.file==b.file && a.path_lo==b.path_lo && a.path_hi==b.path_hi; }

static bool attached(const CupTitlePicaSession *s)
{ return s && s->owner==s && s->generation; }

static bool live(const CupTitlePicaSession *s)
{
    return attached(s) && s->generation==cup_rt_generation() &&
        cup_title_scene_request_is_active(s->title);
}

bool cup_title_pica_open(CupTitlePicaSession *s,const CupTitleSceneRequest *title,
    const CupPicaArchiveRow *pages,uint32_t n,const CupStageSpritePageRoute *routes,uint32_t count,
    const char *path,void *scratch,size_t scratch_bytes,size_t resident_limit,
    bool (*done)(void *,uint32_t,uint64_t),void *device,const CupPicaTextureOps *ops,void *texture)
{
    const uint32_t g=cup_rt_generation();
    if (!s || s->owner || s->generation || s->drawing || !title || !g || title->generation!=g ||
        !cup_title_scene_request_is_active(title) || !pages || !n || n>4096u || !routes ||
        !count || count>256u || !resident_limit || !ops || !ops->permit || !ops->create ||
        !ops->upload || !ops->destroy) return false;
    for (uint32_t i=0;i<n;++i)
        if (!pages[i].bytes || pages[i].bytes>resident_limit) return false;
    for (uint32_t i=0;i<count;++i) {
        if (!routes[i].renderer.file || !(routes[i].renderer.path_lo||routes[i].renderer.path_hi))
            return false;
        for (uint32_t j=0;j<i;++j)
            if (equal(routes[i].renderer,routes[j].renderer)) return false;
    }
    if (!cup_pica_archive_open(&s->archive,g,path,pages,n,scratch,scratch_bytes,done,device))
        return false;
    if (!cup_pica_pages_init(&s->cache,g,resident_limit,cup_pica_archive_ops(),&s->archive,ops,texture)) {
        (void)cup_pica_archive_close(&s->archive,g);
        return false;
    }
    s->generation=g;
    s->routes=routes;
    s->route_count=count;
    s->title=title;
    s->owner=s;
    return true;
}

bool cup_title_pica_begin(CupTitlePicaSession *s,uint64_t frame)
{
    if (!live(s) || s->drawing) return false;
    const uint32_t revision=cup_u_scene_membership_world_revision(s->generation);
    if (!revision || !cup_pica_pages_begin(&s->cache,s->generation,frame)) return false;
    s->frame_revision=revision;
    return true;
}

static const CupStageSpritePageRoute *route_for(const CupTitlePicaSession *s,
    const CupBoundSpriteLinks *links,const unsigned char *renderer)
{
    CupRenderObjectKey key;
    if (!live(s) || !cup_u_read_renderer_source(links,renderer,&key)) return 0;
    for (uint32_t i=0;i<s->route_count;++i)
        if (equal(key,s->routes[i].renderer)) return s->routes+i;
    return 0;
}

bool cup_title_pica_get(CupTitlePicaSession *s,const CupBoundSpriteLinks *links,
    const unsigned char *renderer,const unsigned char *sprite,uint32_t plane,uint32_t page,CupPicaPageTicket *out)
{
    if (!out || !s || s->drawing) return false;
    const CupStageSpritePageRoute *route=route_for(s,links,renderer);
    CupPicaPageTicket ticket;
    if (!route || !cup_u_acquire_stage_sprite_page(route,links,renderer,sprite,plane,page,&s->cache,&ticket)
        || !live(s)) return false;
    *out=ticket;
    return true;
}

static bool renderable(const CupTitlePicaSession *s,uint32_t revision,const unsigned char *transform,
    const CupPicaSpriteDraw *draw)
{
    CupSpriteRendererAppearance appearance;
    uint32_t active=0;
    return live(s) && revision && s->frame_revision==revision &&
        cup_u_scene_membership_world_revision(s->generation)==revision &&
        cup_u_scene_contains_live(s->generation,draw->renderer,CUP_NATIVE_SPRITE_RENDERER,transform) &&
        cup_u_read_transform_owner_active_in_hierarchy(transform,CUP_NATIVE_TRANSFORM,&active) && active==1 &&
        cup_u_read_sprite_renderer_appearance(draw->renderer,&appearance) && appearance.enabled==1 &&
        draw->order!=UINT32_MAX && cup_pica_sprite_check_draw(draw);
}

static bool prepare(const CupTitlePicaSession *source,const unsigned char *transform,
    uint32_t page,const CupPicaSpriteDraw *draw,CupTitlePicaDrawAuthority authority,void *context,
    CupPicaPageCache *cache,CupPicaPageTicket *out)
{
    if (!draw || !out || !authority || !live(source) || !cache->open) return false;
    const CupStageSpritePageRoute *route=route_for(source,draw->links,draw->renderer);
    const uint32_t revision=source->frame_revision;
    if (!route || route->alpha.file || route->alpha.path_lo || route->alpha.path_hi ||
        !renderable(source,revision,transform,draw)) return false;
    const uint32_t before=cup_rt_allocation_checkpoint();
    const uint64_t frame=cache->issued;
    CupPicaPageTicket ticket;
    if (!authority(context,source->generation,revision,frame,route,page,draw) ||
        before!=cup_rt_allocation_checkpoint() || frame!=cache->issued ||
        !renderable(source,revision,transform,draw) ||
        !cup_u_acquire_stage_sprite_page(route,draw->links,draw->renderer,draw->sprite,
                                        CUP_STAGE_SPRITE_COLOR,page,cache,&ticket) ||
        ticket.frame!=frame || !renderable(source,revision,transform,draw) ||
        !cup_pica_pages_ticket_slot(cache,&ticket)) return false;
    *out=ticket;
    return true;
}

bool cup_title_pica_prepare_draw(CupTitlePicaSession *s,const unsigned char *transform,
    uint32_t page,const CupPicaSpriteDraw *draw,CupTitlePicaDrawAuthority authority,void *context,
    CupPicaPageTicket *out)
{
    if (!live(s) || s->drawing) return false;
    s->drawing=true;
    const bool ready=prepare(s,transform,page,draw,authority,context,&s->cache,out);
    s->drawing=false;
    return ready;
}

#ifdef __3DS__
bool cup_title_pica_submit_draw(CupTitlePicaSession *s,const unsigned char *transform,
    uint32_t page,const CupPicaSpriteDraw *draw,CupTitlePicaDrawAuthority authority,void *context,
    CupPicaSpriteFrame *frame)
{
    if (!live(s) || s->drawing || !draw || !frame || frame->owner!=frame ||
        frame->submitting || frame->next_order!=draw->order) return false;
    CupPicaPageTicket ticket;
    s->drawing=true;
    const bool submitted=prepare(s,transform,page,draw,authority,context,&s->cache,&ticket) &&
        cup_pica_sprite_submit_on_page(frame,draw,&s->cache,&ticket);
    s->drawing=false;
    return submitted;
}
#endif

void *cup_title_pica_borrow(CupTitlePicaSession *s,const CupPicaPageTicket *ticket)
{
    if (!live(s)) return 0;
    CupPicaTextureSlot *slot=cup_pica_pages_ticket_slot(&s->cache,ticket);
    return slot?cup_pica_texture_borrow(slot):0;
}

bool cup_title_pica_seal(CupTitlePicaSession *s)
{ return attached(s) && !s->drawing && cup_pica_pages_seal(&s->cache,s->generation); }
bool cup_title_pica_ack(CupTitlePicaSession *s,uint64_t frame)
{ return attached(s) && !s->drawing && cup_pica_pages_ack(&s->cache,s->generation,frame); }

bool cup_title_pica_close(CupTitlePicaSession *s)
{
    if (!attached(s) || s->drawing || !cup_pica_pages_close(&s->cache,s->generation)) return false;
    bool closed=cup_pica_archive_close(&s->archive,s->generation);
    s->owner=0;
    s->generation=0;
    s->title=0;
    s->routes=0;
    s->route_count=0;
    s->frame_revision=0;
    return closed;
}
