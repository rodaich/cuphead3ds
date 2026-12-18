#include "cuphead_start_fx_file_3ds.h"
#include "cuphead_object_arena.h"
#include <3ds/result.h>
#include <3ds/services/fs.h>
#include <3ds/svc.h>
#include <stddef.h>

#define CHUNK (UINT32_C(1)<<20)

static uint32_t path_bytes(const char *path)
{
    if (!path || path[0]!='/' || path[1]!='3' || path[2]!='d' || path[3]!='s' || path[4]!='/')
        return 0;
    unsigned component=0;
    char previous=0;
    for (uint32_t i=5;i<240u;++i) {
        const char c=path[i];
        if (!c || c=='/') {
            if (!component || previous=='.') return 0;
            if (!c) return i+1u;
            component=0;
        } else {
            const int ordinary=(c>='a' && c<='z') || (c>='A' && c<='Z') ||
                               (c>='0' && c<='9') || c=='-' || c=='_';
            if (!(ordinary || (component && c=='.')) || ++component>96u) return 0;
        }
        previous=c;
    }
    return 0;
}

static int live(const CupStartFxFile3ds *s)
{
    return s && s->owner==s && s->file && s->generation && s->generation==cup_rt_generation();
}

static int exact_size(void *context,uint32_t *out)
{
    CupStartFxFile3ds *s=context;
    if (!out || !live(s) || s->busy) return 0;
    s->busy=1;
    u64 size=0;
    const int ok=R_SUCCEEDED(FSFILE_GetSize(s->file,&size)) && size==s->bytes && live(s);
    s->busy=0;
    if (ok) *out=(uint32_t)size;
    return ok;
}

static int read_bytes(void *context,uint32_t offset,void *scratch,uint32_t count)
{
    CupStartFxFile3ds *s=context;
    if (!live(s) || s->busy || !scratch || !count || offset>s->bytes || count>s->bytes-offset)
        return 0;
    s->busy=1;
    uint8_t *dest=scratch;
    int ok=1;
    while (count) {
        const uint32_t chunk=count>CHUNK?CHUNK:count;
        u32 got=0;
        if (R_FAILED(FSFILE_Read(s->file,&got,offset,dest,chunk)) || got!=chunk || !live(s)) {
            ok=0;
            break;
        }
        offset+=chunk;
        dest+=chunk;
        count-=chunk;
    }
    s->busy=0;
    return ok;
}

int cup_start_fx_file_3ds_open(CupStartFxFile3ds *s,uint32_t generation,const char *path,
    const CupStartFxTexturePlan *plan,const CupStartFxPayloadCatalog *catalog,
    unsigned char **wrappers,uint32_t capacity,CupStartFxTextureInput *out)
{
    if (!s || s->owner || s->busy || s->used || s->file || s->payload.owner ||
        !generation || generation!=cup_rt_generation() ||
        !catalog || !catalog->bytes || catalog->bytes>CUP_START_FX_PAYLOAD_MAX || !out) return 0;
    const uint32_t length=path_bytes(path);
    if (!length || R_FAILED(fsInit())) return 0;
    Handle file=0;
    const FS_Path archive={PATH_EMPTY,1,""};
    const FS_Path name={PATH_ASCII,length,path};
    if (R_FAILED(FSUSER_OpenFileDirectly(&file,ARCHIVE_SDMC,archive,name,FS_OPEN_READ,0)) || !file) {
        fsExit();
        return 0;
    }
    s->owner=s;
    s->file=file;
    s->generation=generation;
    s->bytes=catalog->bytes;
    uint32_t size=0;
    const CupStartFxPayloadIO io={s,exact_size,read_bytes};
    if (!exact_size(s,&size) || !cup_start_fx_payload_bind(&s->payload,generation,plan,catalog,
                                                         &io,wrappers,capacity,out)) {
        (void)cup_start_fx_file_3ds_close(s);
        return 0;
    }
    s->input=*out;
    s->used=1;
    return 1;
}

int cup_start_fx_file_3ds_bind_cache(CupStartFxFile3ds *s,CupStartFxTextureCache *cache)
{
    if (!live(s) || !s->used || s->busy || s->payload.busy || s->cache ||
        s->input.context!=&s->payload ||
        !cup_start_fx_bind(cache,s->generation,s->payload.plan,&s->input)) return 0;
    s->cache=cache;
    return 1;
}

CupStartFxPayload *cup_start_fx_file_3ds_payload(CupStartFxFile3ds *s,
    const CupStartFxTextureCache *cache)
{
    if (!live(s) || !s->used || !cache || s->cache!=cache ||
        cache->generation!=s->generation || cache->plan!=s->payload.plan ||
        cache->input.context!=&s->payload || !s->payload.opened || !cache->cached ||
        s->busy || s->payload.busy || cache->busy) return NULL;
    return &s->payload;
}

static CupStartFxPayload *borrow_views(void *opaque,uint32_t generation)
{
    CupStartFxFile3ds *s=opaque;
    if (!s || s->generation!=generation || !s->views ||
        s->views->payload_context!=s || s->views->borrow_payload!=borrow_views) return NULL;
    return cup_start_fx_file_3ds_payload(s,s->cache);
}

int cup_start_fx_file_3ds_bind_views(CupStartFxFile3ds *s,CupOpeningFxViews *v)
{
    if (!live(s) || !s->used || s->busy || !s->cache || s->views || !v ||
        v->payload || v->borrow_payload || v->payload_context || v->draw_payload ||
        v->busy || v->submit || v->ticket_address) return 0;
    v->payload_context=s;
    v->borrow_payload=borrow_views;
    s->views=v;
    return 1;
}

int cup_start_fx_file_3ds_mount_scene(CupStartFxFile3ds *s,CupStartFxTextureCache *cache,
    CupOpeningFxViews *v,CupBootStartServices *boot)
{
    if (!s || s->boot || s->cache || s->views || !boot || boot->textures ||
        !cup_start_fx_file_3ds_bind_cache(s,cache)) return 0;
    if (!cup_start_fx_file_3ds_bind_views(s,v)) {
        *cache=(CupStartFxTextureCache){0};
        s->cache=NULL;
        return 0;
    }
    s->boot=boot;
    boot->textures=cache;
    return 1;
}

int cup_start_fx_file_3ds_close(CupStartFxFile3ds *s)
{
    /* The file is owned independently of its arena; failures can unbind the
     * arena first, but no in-progress reader may access a closing file. */
    if (!s || s->owner!=s || !s->file || s->busy || s->payload.busy ||
        (s->cache && s->cache->busy) ||
        (s->views && (s->views->busy || s->views->ticket_address || s->views->draw_payload)))
        return 0;
    if (s->views) {
        s->views->payload_context=NULL;
        s->views->borrow_payload=NULL;
    }
    if (s->boot && s->boot->textures==s->cache) s->boot->textures=NULL;
    if (s->cache) *s->cache=(CupStartFxTextureCache){0};
    const Handle file=s->file;
    *s=(CupStartFxFile3ds){.used=s->used};
    const int ok=R_SUCCEEDED(FSFILE_Close(file));
    if (!ok) (void)svcCloseHandle(file);
    fsExit();
    return ok;
}
