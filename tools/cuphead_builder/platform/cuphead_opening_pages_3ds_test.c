#include "cuphead_opening_pages_3ds.h"
#include <assert.h>
#include <string.h>

static CupOpeningPages3ds bank;
static CupOpeningOffscreen3ds camera;
static C3D_RenderTarget target;
static u32 linear[CUP_OPENING_RT_BYTES/4];
static unsigned char scratch[256],payload[256],handle;
static uint32_t generation=7;
static unsigned uploaded,deleted,allow_retire;

uint32_t cup_rt_generation(void) {return generation;}
bool cup_opening_offscreen_3ds_device_done(void *ctx,uint32_t g,uint64_t frame)
{
    assert(ctx==&camera);
    return !camera.busy && g==camera.generation && frame && frame==camera.completed_frame;
}
static bool permit(void *ctx,void *tex,CupPicaTextureUse use)
{
    assert(ctx==&camera);
    if (use==CUP_PICA_BEFORE_CREATE) return tex==NULL;
    return tex==&handle && (use!=CUP_PICA_BEFORE_RETIRE || allow_retire);
}
static void *create(void *ctx,uint16_t w,uint16_t h)
{ assert(ctx==&camera && w==8 && h==8);return &handle; }
static bool upload(void *ctx,void *tex,const void *data,size_t n)
{
    assert(ctx==&camera && tex==&handle && data==bank.archive.scratch && n==sizeof payload &&
           memcmp(data,payload,n)==0);++uploaded;return true;
}
static void destroy(void *ctx,void *tex)
{ assert(ctx==&camera && tex==&handle);++deleted; }

int main(int argc,char **argv)
{
    assert(argc==2);
    camera.owner=&camera;camera.target=&target;camera.linear=linear;
    const CupPicaTextureOps ops={permit,create,upload,destroy};
    CupPicaArchiveRow row={{1,2,0,0},8,8,0,sizeof payload,{
        0xf2,0xe0,0x07,0x85,0xe4,0xfa,0xe9,0x8b,
        0x43,0xdf,0xf8,0xae,0x2f,0x3c,0x03,0x9c,
        0xad,0x02,0x84,0x50,0x9e,0xe8,0x6a,0x43,
        0x97,0x08,0xea,0xe4,0x33,0x6c,0x84,0x04}};
    for (unsigned i=0;i<sizeof payload;++i) payload[i]=(unsigned char)(i^0x91);
    FILE *f=fopen(argv[1],"wb");
    assert(f && fwrite(payload,1,sizeof payload,f)==sizeof payload && !fclose(f));
    assert(!cup_opening_pages_3ds_open(&bank,&camera,argv[1],&row,1,linear,sizeof scratch,256,&ops,&camera));
    assert(!cup_opening_pages_3ds_open(&bank,&camera,argv[1],&row,1,scratch,sizeof scratch,255,&ops,&camera));
    CupPicaPageGeometryRow geometry={.key=row.key,.source_rect={0,0,8,8}};
    CupStageSpritePageRoute route={.renderer={1,42,0},.sprite={1,43,0},.color={1,2,0}};
    CupOpeningPageCatalog catalog={1,1,1,&row,&geometry,&route};
    assert(!cup_opening_pages_3ds_open_catalog(&bank,&camera,argv[1],&catalog,scratch,sizeof scratch,256,&ops,&camera));
    catalog.build_index=0;
    catalog.page_count=0;
    assert(!cup_opening_pages_3ds_open_catalog(&bank,&camera,argv[1],&catalog,scratch,sizeof scratch,256,&ops,&camera));
    catalog.page_count=1;
    ++geometry.key.page;
    assert(!cup_opening_pages_3ds_open_catalog(&bank,&camera,argv[1],&catalog,scratch,sizeof scratch,256,&ops,&camera));
    --geometry.key.page;
    ++route.color.path_lo;
    assert(!cup_opening_pages_3ds_open_catalog(&bank,&camera,argv[1],&catalog,scratch,sizeof scratch,256,&ops,&camera));
    --route.color.path_lo;
    assert(cup_opening_pages_3ds_open_catalog(&bank,&camera,argv[1],&catalog,scratch,sizeof scratch,256,&ops,&camera));
    assert(!cup_opening_pages_3ds_cache(&bank,NULL));
    CupOpeningOffscreen3ds other=camera;
    assert(!cup_opening_pages_3ds_cache(&bank,&other));
    CupPicaPageCache *cache=cup_opening_pages_3ds_cache(&bank,&camera);
    assert(cache==&bank.cache);
    camera.generation=generation;camera.last_frame=1;
    CupPicaPageTicket ticket;
    assert(cup_pica_pages_begin(cache,generation,1));
    CupPicaPageKey wrong={1,3,0,0};
    assert(!cup_pica_pages_acquire(cache,generation,wrong,&ticket) && !uploaded);
    assert(cup_pica_pages_acquire(cache,generation,row.key,&ticket) && uploaded==1);
    assert(cup_pica_texture_borrow(cup_pica_pages_ticket_slot(cache,&ticket))==&handle);
    assert(!cup_opening_pages_3ds_close(&bank));
    assert(cup_pica_pages_seal(cache,generation));
    assert(!cup_pica_pages_ack(cache,generation,1) && !cup_opening_pages_3ds_close(&bank));
    camera.completed_frame=1;camera.busy=1;
    assert(!cup_pica_pages_ack(cache,generation,1) && !cup_opening_pages_3ds_close(&bank));
    camera.busy=0;
    assert(cup_pica_pages_ack(cache,generation,1));
    assert(!cup_opening_pages_3ds_close(&bank) && bank.archive.file && !deleted);
    allow_retire=1;
    assert(cup_opening_pages_3ds_close(&bank) && !bank.archive.file && deleted==1);
    assert(!cup_opening_pages_3ds_cache(&bank,&camera));
    ++generation;
    camera.generation=0;camera.last_frame=0;camera.completed_frame=0;
    assert(!cup_opening_pages_3ds_open_measured(&bank,&camera,argv[1],&catalog,255,256,&ops,&camera));
    assert(!bank.owner && !bank.owned_scratch);
    row.bytes=255;
    assert(!cup_opening_pages_3ds_open_measured(&bank,&camera,argv[1],&catalog,1024,256,&ops,&camera));
    row.bytes=256;
    assert(cup_opening_pages_3ds_open_measured(&bank,&camera,argv[1],&catalog,1024,256,&ops,&camera));
    assert(bank.owned_scratch==bank.archive.scratch && bank.archive.scratch_bytes==256);
    ++generation;
    assert(!cup_opening_pages_3ds_close(&bank) && bank.owned_scratch);
    --generation;
    assert(cup_opening_pages_3ds_close(&bank) && !bank.owned_scratch);
    return 0;
}
