#include "cuphead_pica_page_residency.h"

static bool valid(const CupPicaPageCache *cache,uint32_t generation)
{
    return cache && cache->owner==cache && cache->generation==generation && !cache->busy;
}

bool cup_pica_pages_init(CupPicaPageCache *cache,uint32_t generation,size_t limit,
    const CupPicaPageOps *ops,void *ctx,const CupPicaTextureOps *textures,void *texture_ctx)
{
    if (!cache || cache->owner || cache->used || cache->open || cache->busy ||
        generation<=cache->newest_generation || limit<256u || !ops ||
        !ops->resolve || !ops->device_done || !textures || !textures->permit ||
        !textures->create || !textures->upload || !textures->destroy)
        return false;
    for (unsigned i=0;i<CUP_PICA_RESIDENT_SLOTS;++i)
        if (cache->entries[i].bytes || cache->entries[i].texture.owner)
            return false;
    cache->generation=cache->newest_generation=generation;
    cache->limit=limit;
    cache->issued=cache->sealed=cache->done=cache->lru=0;
    cache->ops=*ops;
    cache->texture_ops=*textures;
    cache->ctx=ctx;
    cache->texture_ctx=texture_ctx;
    cache->owner=cache;
    return true;
}

bool cup_pica_pages_begin(CupPicaPageCache *cache,uint32_t generation,uint64_t frame)
{
    if (!valid(cache,generation) || cache->open || frame<=cache->issued)
        return false;
    cache->issued=frame;
    cache->open=true;
    return true;
}

bool cup_pica_pages_seal(CupPicaPageCache *cache,uint32_t generation)
{
    if (!valid(cache,generation) || !cache->open)
        return false;
    cache->sealed=cache->issued;
    cache->open=false;
    return true;
}

bool cup_pica_pages_ack(CupPicaPageCache *cache,uint32_t generation,uint64_t completed_frame)
{
    if (!valid(cache,generation) || completed_frame<=cache->done || completed_frame>cache->sealed)
        return false;
    cache->busy=true;
    const bool done=cache->ops.device_done(cache->ctx,generation,completed_frame);
    if (done)
        cache->done=completed_frame;
    cache->busy=false;
    return done;
}

static bool key_equal(CupPicaPageKey a,CupPicaPageKey b)
{
    return a.file==b.file && a.path_lo==b.path_lo && a.path_hi==b.path_hi && a.page==b.page;
}

static bool edge(uint32_t v)
{
    return v>=8u && v<=1024u && !(v&(v-1u));
}

static bool retire(CupPicaPageCache *cache,CupPicaResidentPage *entry)
{
    if (!entry->bytes || entry->last_frame>cache->done || entry->bytes>cache->used ||
        !cup_pica_texture_retire(&entry->texture))
        return false;
    cache->used-=entry->bytes;
    entry->bytes=0;
    entry->last_frame=entry->lru=0;
    return true;
}

static unsigned allocate(CupPicaPageCache *cache,CupPicaPageKey key)
{
    CupPicaPageData data={0};
    if (!cache->ops.resolve(cache->ctx,cache->generation,key,&data) ||
        !data.tiled || !edge(data.width) || !edge(data.height) ||
        data.bytes!=(size_t)data.width*data.height*4u || data.bytes>cache->limit)
        return CUP_PICA_RESIDENT_SLOTS;
    uint32_t tried=0;
    for (;;) {
        unsigned empty=CUP_PICA_RESIDENT_SLOTS, oldest=CUP_PICA_RESIDENT_SLOTS;
        for (unsigned i=0;i<CUP_PICA_RESIDENT_SLOTS;++i) {
            const CupPicaResidentPage *entry=&cache->entries[i];
            if (!entry->bytes) {
                if (empty==CUP_PICA_RESIDENT_SLOTS)
                    empty=i;
            } else if (!(tried&(UINT32_C(1)<<i)) && entry->last_frame<=cache->done &&
                       (oldest==CUP_PICA_RESIDENT_SLOTS || entry->lru<cache->entries[oldest].lru)) {
                oldest=i;
            }
        }
        if (empty<CUP_PICA_RESIDENT_SLOTS && data.bytes<=cache->limit-cache->used) {
            CupPicaResidentPage *entry=&cache->entries[empty];
            if (!cup_pica_texture_load(&entry->texture,&cache->texture_ops,cache->texture_ctx,
                                       data.width,data.height,data.tiled,data.bytes))
                return CUP_PICA_RESIDENT_SLOTS;
            cache->used+=data.bytes;
            entry->bytes=data.bytes;
            entry->key=key;
            return empty;
        }
        if (oldest==CUP_PICA_RESIDENT_SLOTS)
            return CUP_PICA_RESIDENT_SLOTS;
        tried|=UINT32_C(1)<<oldest;
        (void)retire(cache,&cache->entries[oldest]); /* a still-bound candidate is skipped */
    }
}

bool cup_pica_pages_acquire(CupPicaPageCache *cache,uint32_t generation,CupPicaPageKey key,
    CupPicaPageTicket *out)
{
    if (!valid(cache,generation) || !cache->open || !out || !key.file ||
        !(key.path_lo||key.path_hi) || cache->lru==UINT64_MAX || cache->used>cache->limit)
        return false;
    cache->busy=true;
    unsigned index;
    for (index=0;index<CUP_PICA_RESIDENT_SLOTS;++index)
        if (cache->entries[index].bytes && key_equal(cache->entries[index].key,key))
            break;
    if (index==CUP_PICA_RESIDENT_SLOTS)
        index=allocate(cache,key);
    if (index<CUP_PICA_RESIDENT_SLOTS) {
        CupPicaResidentPage *entry=&cache->entries[index];
        entry->last_frame=cache->issued;
        entry->lru=++cache->lru;
        *out=(CupPicaPageTicket){cache,key,generation,cache->issued,index};
    }
    cache->busy=false;
    return index<CUP_PICA_RESIDENT_SLOTS;
}

CupPicaTextureSlot *cup_pica_pages_ticket_slot(CupPicaPageCache *cache,const CupPicaPageTicket *ticket)
{
    if (!ticket || !valid(cache,ticket->generation) || !cache->open ||
        ticket->owner!=cache || ticket->frame!=cache->issued || ticket->index>=CUP_PICA_RESIDENT_SLOTS)
        return NULL;
    CupPicaResidentPage *entry=&cache->entries[ticket->index];
    if (!entry->bytes || entry->last_frame!=ticket->frame || !key_equal(entry->key,ticket->key) ||
        entry->texture.owner!=&entry->texture)
        return NULL;
    return &entry->texture;
}

bool cup_pica_pages_close(CupPicaPageCache *cache,uint32_t generation)
{
    if (!valid(cache,generation) || cache->open || cache->done<cache->sealed)
        return false;
    cache->busy=true;
    for (unsigned i=0;i<CUP_PICA_RESIDENT_SLOTS;++i)
        if (cache->entries[i].bytes)
            (void)retire(cache,&cache->entries[i]);
    cache->busy=false;
    if (cache->used)
        return false;
    cache->owner=NULL;
    cache->generation=0;
    return true;
}
