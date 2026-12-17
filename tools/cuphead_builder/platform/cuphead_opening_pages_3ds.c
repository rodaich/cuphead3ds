#include "cuphead_opening_pages_3ds.h"
#include "cuphead_object_arena.h"
#include <stdlib.h>

static bool attached(const CupOpeningPages3ds *s)
{
    return s && s->owner==s && s->generation &&
        s->archive.owner==&s->archive && s->archive.generation==s->generation &&
        s->cache.owner==&s->cache && s->cache.generation==s->generation;
}

static bool disjoint(const void *a,size_t an,const void *b,size_t bn)
{
    const uintptr_t x=(uintptr_t)a,y=(uintptr_t)b;
    return x && y && an && bn && an<=UINTPTR_MAX-x && bn<=UINTPTR_MAX-y &&
        (x+an<=y || y+bn<=x);
}

bool cup_opening_pages_3ds_open(CupOpeningPages3ds *s,CupOpeningOffscreen3ds *offscreen,
    const char *path,const CupPicaArchiveRow *rows,uint32_t count,void *scratch,size_t scratch_bytes,
    size_t budget,const CupPicaTextureOps *ops,void *texture_ctx)
{
    const uint32_t g=cup_rt_generation();
    if (!s || s->owner || s->generation || !g || g<=s->cache.newest_generation ||
        !offscreen || offscreen->owner!=offscreen || offscreen->busy ||
        !offscreen->target || offscreen->generation || offscreen->last_frame ||
        !disjoint(scratch,scratch_bytes,offscreen->linear,CUP_OPENING_RT_BYTES) ||
        !rows || !count || count>4096u || budget<256u || !ops ||
        !ops->permit || !ops->create || !ops->upload || !ops->destroy) return false;
    for (uint32_t i=0;i<count;++i)
        if (rows[i].bytes>budget) return false;
    if (!cup_pica_archive_open(&s->archive,g,path,rows,count,scratch,scratch_bytes,
            cup_opening_offscreen_3ds_device_done,offscreen)) return false;
    if (!cup_pica_pages_init(&s->cache,g,budget,cup_pica_archive_ops(),&s->archive,ops,texture_ctx)) {
        (void)cup_pica_archive_close(&s->archive,g);
        return false;
    }
    s->generation=g;
    s->offscreen=offscreen;
    s->owner=s;
    return true;
}

bool cup_opening_pages_3ds_open_catalog(CupOpeningPages3ds *s,CupOpeningOffscreen3ds *offscreen,
    const char *path,const CupOpeningPageCatalog *catalog,void *scratch,size_t scratch_bytes,
    size_t budget,const CupPicaTextureOps *ops,void *texture_ctx)
{
    if (!catalog || catalog->build_index || !catalog->pages || !catalog->geometry || !catalog->routes ||
        !catalog->page_count || catalog->page_count>4096u ||
        !catalog->route_count || catalog->route_count>256u) return false;
    for (uint32_t i=0;i<catalog->page_count;++i) {
        const CupPicaArchiveRow *p=&catalog->pages[i];
        const CupPicaPageGeometryRow *r=&catalog->geometry[i];
        if (p->key.file!=r->key.file || p->key.path_lo!=r->key.path_lo ||
            p->key.path_hi!=r->key.path_hi || p->key.page!=r->key.page ||
            p->width!=r->source_rect[2] || p->height!=r->source_rect[3]) return false;
        bool matches=false;
        for (uint32_t j=0;j<catalog->route_count && !matches;++j) {
            const CupRenderObjectKey a=catalog->routes[j].color,b=catalog->routes[j].alpha;
            matches=(p->key.file==a.file && p->key.path_lo==a.path_lo && p->key.path_hi==a.path_hi) ||
                (p->key.file==b.file && p->key.path_lo==b.path_lo && p->key.path_hi==b.path_hi);
        }
        if (!matches) return false;
    }
    if (!cup_opening_pages_3ds_open(s,offscreen,path,catalog->pages,catalog->page_count,scratch,
            scratch_bytes,budget,ops,texture_ctx)) return false;
    s->catalog=catalog;
    return true;
}

static bool edge(uint32_t n)
{
    return n>=8u && n<=1024u && !(n&(n-1u));
}

bool cup_opening_pages_3ds_open_measured(CupOpeningPages3ds *s,CupOpeningOffscreen3ds *offscreen,
    const char *path,const CupOpeningPageCatalog *catalog,size_t max_scratch,size_t budget,
    const CupPicaTextureOps *ops,void *texture_ctx)
{
    if (!s || s->owner || s->owned_scratch || !catalog || catalog->build_index ||
        !catalog->pages || !catalog->page_count || catalog->page_count>4096u ||
        !catalog->geometry || !catalog->routes || !catalog->route_count || catalog->route_count>256u)
        return false;
    size_t largest=0;
    for (uint32_t i=0;i<catalog->page_count;++i) {
        const CupPicaArchiveRow *r=&catalog->pages[i];
        if (!edge(r->width) || !edge(r->height) || r->bytes!=(uint32_t)r->width*r->height*4u ||
            r->bytes>max_scratch || r->bytes>budget) return false;
        if (r->bytes>largest) largest=r->bytes;
    }
    void *scratch=malloc(largest);
    if (!scratch) return false;
    if (!cup_opening_pages_3ds_open_catalog(s,offscreen,path,catalog,scratch,largest,budget,ops,texture_ctx)) {
        free(scratch);
        return false;
    }
    s->owned_scratch=scratch;
    return true;
}

CupPicaPageCache *cup_opening_pages_3ds_cache(CupOpeningPages3ds *s,const CupOpeningOffscreen3ds *offscreen)
{
    return attached(s) && s->generation==cup_rt_generation() && offscreen &&
        s->offscreen==offscreen && offscreen->owner==offscreen ? &s->cache : NULL;
}

bool cup_opening_pages_3ds_close(CupOpeningPages3ds *s)
{
    if (!attached(s) || s->generation!=cup_rt_generation() ||
        s->offscreen->owner!=s->offscreen || s->offscreen->busy ||
        !cup_pica_pages_close(&s->cache,s->generation)) return false;
    const bool closed=cup_pica_archive_close(&s->archive,s->generation);
    free(s->owned_scratch);
    s->owned_scratch=NULL;
    s->catalog=NULL;
    s->offscreen=NULL;
    s->generation=0;
    s->owner=NULL;
    return closed;
}
