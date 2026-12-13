#include "cuphead_title_pica_session.h"
#include "cuphead_object_arena.h"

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
    if (!s || s->owner || s->generation || !title || !g || title->generation!=g ||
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
{ return live(s) && cup_pica_pages_begin(&s->cache,s->generation,frame); }

bool cup_title_pica_get(CupTitlePicaSession *s,const CupBoundSpriteLinks *links,
    const unsigned char *renderer,const unsigned char *sprite,uint32_t plane,uint32_t page,CupPicaPageTicket *out)
{
    CupRenderObjectKey key;
    if (!out || !live(s) || !cup_u_read_renderer_source(links,renderer,&key)) return false;
    for (uint32_t i=0;i<s->route_count;++i)
        if (equal(key,s->routes[i].renderer)) {
            CupPicaPageTicket ticket;
            if (!cup_u_acquire_stage_sprite_page(s->routes+i,links,renderer,sprite,plane,page,&s->cache,&ticket)
                || !live(s)) return false;
            *out=ticket;
            return true;
        }
    return false;
}

void *cup_title_pica_borrow(CupTitlePicaSession *s,const CupPicaPageTicket *ticket)
{
    if (!live(s)) return 0;
    CupPicaTextureSlot *slot=cup_pica_pages_ticket_slot(&s->cache,ticket);
    return slot?cup_pica_texture_borrow(slot):0;
}

bool cup_title_pica_seal(CupTitlePicaSession *s)
{ return attached(s) && cup_pica_pages_seal(&s->cache,s->generation); }
bool cup_title_pica_ack(CupTitlePicaSession *s,uint64_t frame)
{ return attached(s) && cup_pica_pages_ack(&s->cache,s->generation,frame); }

bool cup_title_pica_close(CupTitlePicaSession *s)
{
    if (!attached(s) || !cup_pica_pages_close(&s->cache,s->generation)) return false;
    bool closed=cup_pica_archive_close(&s->archive,s->generation);
    s->owner=0;
    s->generation=0;
    s->title=0;
    s->routes=0;
    s->route_count=0;
    return closed;
}
