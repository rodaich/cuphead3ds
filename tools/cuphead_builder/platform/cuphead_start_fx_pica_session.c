#include "cuphead_start_fx_pica_session.h"
#include "cuphead_object_arena.h"

static bool attached(const CupStartFxPicaSession *s)
{
    return s && s->owner==s && s->generation && s->archive.owner==&s->archive &&
        s->cache.owner==&s->cache;
}
static bool live(const CupStartFxPicaSession *s)
{
    return attached(s) && s->generation==cup_rt_generation();
}

bool cup_start_fx_pica_session_open(CupStartFxPicaSession *s,uint32_t g,const CupStartFxPayload *payload,
    const CupStartFxPicaCatalog *catalog,const char *path,void *scratch,size_t scratch_bytes,size_t resident_limit,
    bool (*done)(void *,uint32_t,uint64_t),void *device,const CupPicaTextureOps *texture,void *texture_ctx)
{
    if (!s || s->owner || s->generation || s->wrappers.owner || !g || g!=cup_rt_generation() ||
        !resident_limit || !texture || !texture->permit || !texture->create || !texture->upload ||
        !texture->destroy) return false;
    CupStartFxPicaBinding preflight={0};
    if (!cup_start_fx_pica_bind(&preflight,g,payload,catalog)) return false;
    for (uint32_t i=0;i<catalog->count;++i)
        if (catalog->rows[i].bytes>resident_limit) return false;

    if (!cup_pica_archive_open(&s->archive,g,path,catalog->rows,catalog->count,scratch,scratch_bytes,done,device))
        return false;
    if (!cup_start_fx_pica_bind(&s->wrappers,g,payload,catalog) ||
        !cup_pica_pages_init(&s->cache,g,resident_limit,cup_pica_archive_ops(),&s->archive,texture,texture_ctx)) {
        (void)cup_pica_archive_close(&s->archive,g);
        s->wrappers=(CupStartFxPicaBinding){0};
        return false;
    }
    s->generation=g;
    s->owner=s;
    return true;
}

#ifdef __3DS__
bool cup_start_fx_pica_session_open_citro3d(CupStartFxPicaSession *s,uint32_t g,const CupStartFxPayload *payload,
    const CupStartFxPicaCatalog *catalog,const char *path,void *scratch,size_t scratch_bytes,size_t resident_limit,
    bool (*done)(void *,uint32_t,uint64_t),void *device,CupPicaCitro3dGate *gate)
{
    return gate && gate->permit && cup_start_fx_pica_session_open(s,g,payload,catalog,path,scratch,scratch_bytes,
        resident_limit,done,device,cup_pica_citro3d_ops(),gate);
}
#endif

bool cup_start_fx_pica_session_begin(CupStartFxPicaSession *s,uint64_t frame)
{
    return live(s) && cup_pica_pages_begin(&s->cache,s->generation,frame);
}
bool cup_start_fx_pica_session_seal(CupStartFxPicaSession *s)
{
    return attached(s) && cup_pica_pages_seal(&s->cache,s->generation);
}
bool cup_start_fx_pica_session_ack(CupStartFxPicaSession *s,uint64_t frame)
{
    return attached(s) && cup_pica_pages_ack(&s->cache,s->generation,frame);
}
bool cup_start_fx_pica_session_select(CupStartFxPicaSession *s,const unsigned char *texture,CupPicaPageTicket *out)
{
    CupPicaPageKey k;
    return live(s) && cup_start_fx_pica_page_key(&s->wrappers,texture,&k) &&
        cup_pica_pages_acquire(&s->cache,s->generation,k,out) && live(s);
}
void *cup_start_fx_pica_session_borrow(CupStartFxPicaSession *s,const CupPicaPageTicket *ticket)
{
    if (!live(s)) return 0;
    CupPicaTextureSlot *slot=cup_pica_pages_ticket_slot(&s->cache,ticket);
    return slot?cup_pica_texture_borrow(slot):0;
}
bool cup_start_fx_pica_session_close(CupStartFxPicaSession *s)
{
    if (!attached(s) || !cup_pica_pages_close(&s->cache,s->generation)) return false;
    bool closed=cup_pica_archive_close(&s->archive,s->generation);
    s->owner=0;
    s->generation=0;
    s->wrappers=(CupStartFxPicaBinding){0};
    return closed;
}
