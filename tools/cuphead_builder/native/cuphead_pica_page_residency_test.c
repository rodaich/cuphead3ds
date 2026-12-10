#include "cuphead_pica_page_residency.h"
#include <assert.h>
#include <stdlib.h>
#include <string.h>

typedef struct { unsigned char first; size_t bytes; } Handle;
static CupPicaPageCache cache;
static unsigned char pixels[7][512];
static unsigned evicted[16], frees, loads, lookups;
static unsigned char bound;
static uint64_t gpu_done;
static bool upload_fault;

static CupPicaPageKey key(unsigned page)
{
    return (CupPicaPageKey){12,87,0,page};
}

static bool permit(void *ctx,void *ptr,CupPicaTextureUse use)
{
    assert(ctx==&cache);
    if (use==CUP_PICA_BEFORE_RETIRE) {
        assert(ptr);
        return ((Handle *)ptr)->first!=bound;
    }
    return true;
}

static void *create(void *ctx,uint16_t w,uint16_t h)
{
    assert(ctx==&cache && w==8 && (h==8||h==16));
    Handle *hnd=calloc(1,sizeof *hnd);
    assert(hnd);
    hnd->bytes=(size_t)w*h*4u;
    return hnd;
}

static bool upload(void *ctx,void *ptr,const void *data,size_t bytes)
{
    assert(ctx==&cache);
    Handle *hnd=ptr;
    const unsigned char *pixels_arg=data;
    assert(hnd && hnd->bytes==bytes && pixels_arg[0]==pixels_arg[bytes-1]);
    hnd->first=pixels_arg[0];
    ++loads;
    return !upload_fault;
}

static void destroy(void *ctx,void *ptr)
{
    const Handle *hnd=ptr;
    assert(ctx==&cache && hnd && hnd->first && frees<16);
    evicted[frees++]=hnd->first;
    free(ptr);
}

static bool resolve(void *ctx,uint32_t gen,CupPicaPageKey k,CupPicaPageData *out)
{
    CupPicaPageTicket sentinel={0};
    assert(ctx==&cache && (gen==1||gen==2));
    assert(!cup_pica_pages_acquire(&cache,gen,k,&sentinel)); /* re-entry denied */
    ++lookups;
    if (k.file!=12 || k.path_lo!=87 || k.path_hi || k.page>=7)
        return false;
    unsigned h=(k.page==0||k.page==3)?16:8;
    *out=(CupPicaPageData){8,h,pixels[k.page],k.page==6?255:(size_t)8*h*4u};
    return true;
}

static bool done(void *ctx,uint32_t gen,uint64_t sealed)
{
    assert(ctx==&cache && (gen==1||gen==2));
    assert(!cup_pica_pages_ack(&cache,gen,sealed));
    return gpu_done>=sealed;
}

int main(void)
{
    const CupPicaPageOps ops={resolve,done};
    const CupPicaTextureOps textures={permit,create,upload,destroy};
    CupPicaPageTicket a={0},b={0},c={0},d={0};
    for (unsigned i=0;i<7;++i)
        memset(pixels[i],(int)i+31,sizeof pixels[i]);
    assert(cup_pica_pages_init(&cache,1,768,&ops,&cache,&textures,&cache));
    assert(!cup_pica_pages_begin(&cache,2,1));
    assert(cup_pica_pages_begin(&cache,1,1));
    assert(cup_pica_pages_acquire(&cache,1,key(0),&a));
    assert(cup_pica_pages_acquire(&cache,1,key(1),&b));
    assert(cup_pica_pages_acquire(&cache,1,key(1),&b)); /* no second allocation */
    assert(cache.used==768 && loads==2 && lookups==2);
    assert(!cup_pica_pages_acquire(&cache,1,key(2),&c));
    assert(c.owner==NULL && !frees);
    assert(!cup_pica_pages_ack(&cache,1,1));
    assert(cup_pica_pages_ticket_slot(&cache,&a)!=NULL);
    CupPicaPageCache copied=cache;
    assert(!cup_pica_pages_ticket_slot(&copied,&a));
    assert(cup_pica_pages_seal(&cache,1));
    assert(!cup_pica_pages_ticket_slot(&cache,&a));
    assert(!cup_pica_pages_close(&cache,1));
    assert(cup_pica_pages_begin(&cache,1,2));
    assert(!cup_pica_pages_ticket_slot(&cache,&b));
    assert(cup_pica_pages_acquire(&cache,1,key(1),&b));
    assert(!cup_pica_pages_ack(&cache,1,1)); /* sealed, but GPU not done */
    assert(!cup_pica_pages_acquire(&cache,1,key(2),&c));
    gpu_done=1;
    assert(cup_pica_pages_ack(&cache,1,1));
    assert(cup_pica_pages_acquire(&cache,1,key(2),&c));
    assert(cache.used==512 && frees==1 && evicted[0]==31); /* old A only */
    assert(cup_pica_pages_seal(&cache,1));
    gpu_done=2;
    assert(cup_pica_pages_ack(&cache,1,2));
    assert(cup_pica_pages_begin(&cache,1,3));
    assert(!cup_pica_pages_acquire(&cache,1,key(6),&d)); /* invalid span never evicts */
    assert(frees==1 && cache.used==512 && !d.owner);
    bound=32; /* LRU B remains bound despite completed device fence */
    assert(cup_pica_pages_acquire(&cache,1,key(3),&d));
    assert(cache.used==768 && frees==2 && evicted[1]==33);
    assert(cup_pica_pages_seal(&cache,1));
    gpu_done=3;
    assert(cup_pica_pages_ack(&cache,1,3));
    assert(!cup_pica_pages_close(&cache,1)); /* C3D gate still refuses B */
    assert(cache.used==256 && frees==3 && evicted[2]==34);
    bound=0;
    assert(cup_pica_pages_close(&cache,1));
    assert(frees==4 && evicted[3]==32 && !cache.used);
    assert(!cup_pica_pages_init(&cache,1,768,&ops,&cache,&textures,&cache));
    assert(cup_pica_pages_init(&cache,2,256,&ops,&cache,&textures,&cache));
    assert(cup_pica_pages_begin(&cache,2,1));
    assert(!cup_pica_pages_ticket_slot(&cache,&a));
    upload_fault=true;
    assert(!cup_pica_pages_acquire(&cache,2,key(1),&b));
    assert(!cache.used && frees==5 && evicted[4]==32);
    assert(b.generation==1 && b.frame==2); /* result unchanged */
    assert(cup_pica_pages_seal(&cache,2));
    assert(cup_pica_pages_ack(&cache,2,1));
    assert(cup_pica_pages_close(&cache,2));
    return 0;
}
