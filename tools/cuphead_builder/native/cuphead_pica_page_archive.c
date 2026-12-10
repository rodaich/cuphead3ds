#include "cuphead_pica_page_archive.h"
#include "cuphead_sha256.h"

#define MAX_BYTES (UINT32_C(1)<<29)
#define MAX_ROWS 4096u

static int compare(CupPicaPageKey a,CupPicaPageKey b)
{
#define ORDER(w) if (a.w!=b.w) return a.w<b.w ? -1 : 1
    ORDER(file);ORDER(path_lo);ORDER(path_hi);ORDER(page);
#undef ORDER
    return 0;
}

static bool edge(uint32_t n) { return n>=8u && n<=1024u && !(n&(n-1u)); }

bool cup_pica_archive_open(CupPicaArchive *a,uint32_t generation,const char *path,const CupPicaArchiveRow *rows,
    uint32_t count,void *scratch,size_t scratch_bytes,bool (*device_done)(void *,uint32_t,uint64_t),void *device_ctx)
{
    if (!a || a->owner || !generation || generation<=a->newest || !path || !rows || !count || count>MAX_ROWS ||
        !scratch || !device_done)
        return false;
    uint32_t total=0;
    for (uint32_t i=0;i<count;++i) {
        const CupPicaArchiveRow *r=&rows[i];
        if (!r->key.file || !(r->key.path_lo || r->key.path_hi) || r->key.page>=256u ||
            (i && compare(rows[i-1].key,r->key)>=0) || !edge(r->width) || !edge(r->height) ||
            r->bytes!=r->width*r->height*4u || r->offset!=total ||
            r->bytes>MAX_BYTES-total || r->bytes>scratch_bytes)
            return false;
        total+=r->bytes;
    }
    FILE *file=fopen(path,"rb");
    if (!file) return false;
    if (fseek(file,0,SEEK_END) || ftell(file)!=(long)total) {
        fclose(file);
        return false;
    }
    a->owner=a;a->file=file;a->generation=a->newest=generation;a->count=count;
    a->rows=rows;a->scratch=scratch;a->scratch_bytes=scratch_bytes;
    a->device_done=device_done;a->device_context=device_ctx;
    return true;
}

static bool resolve(void *ctx,uint32_t generation,CupPicaPageKey key,CupPicaPageData *out)
{
    CupPicaArchive *a=ctx;
    if (!a || a->owner!=a || !generation || generation!=a->generation || !out) return false;
    uint32_t lo=0,hi=a->count;
    while (lo<hi) {
        const uint32_t mid=lo+(hi-lo)/2u;
        const CupPicaArchiveRow *r=&a->rows[mid];
        const int order=compare(key,r->key);
        if (order<0) hi=mid;
        else if (order>0) lo=mid+1u;
        else {
            if (fseek(a->file,(long)r->offset,SEEK_SET) || fread(a->scratch,1,r->bytes,a->file)!=r->bytes ||
                !cup_sha256_matches(a->scratch,r->bytes,r->digest))
                return false;
            *out=(CupPicaPageData){r->width,r->height,a->scratch,r->bytes};
            return true;
        }
    }
    return false;
}

static bool device_done(void *ctx,uint32_t g,uint64_t f)
{
    CupPicaArchive *a=ctx;
    return a && a->owner==a && g==a->generation && a->device_done(a->device_context,g,f);
}

const CupPicaPageOps *cup_pica_archive_ops(void)
{
    static const CupPicaPageOps ops={resolve,device_done};
    return &ops;
}

bool cup_pica_archive_close(CupPicaArchive *a,uint32_t generation)
{
    if (!a || a->owner!=a || generation!=a->generation) return false;
    const int status=fclose(a->file);
    a->file=NULL;a->owner=NULL;a->generation=0;
    return !status;
}
