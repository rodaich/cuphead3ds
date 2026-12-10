#include "cuphead_pica_page_archive.h"

#define MAX_BYTES (UINT32_C(1)<<29)
#define MAX_ROWS 4096u

static uint32_t rot(uint32_t w,unsigned n) { return w>>n | w<<(32u-n); }
static uint32_t get32(const unsigned char *p)
{
    return (uint32_t)p[0]<<24 | (uint32_t)p[1]<<16 | (uint32_t)p[2]<<8 | p[3];
}

static void sha_block(uint32_t h[8],const unsigned char data[64])
{
    static const uint32_t k[64]={
        0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
        0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
        0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
        0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
        0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
        0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
        0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
        0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2};
    uint32_t w[64],a=h[0],b=h[1],c=h[2],d=h[3],e=h[4],f=h[5],g=h[6],v=h[7];
    for (unsigned i=0;i<16;++i) w[i]=get32(data+4u*i);
    for (unsigned i=16;i<64;++i) {
        const uint32_t x=w[i-15],y=w[i-2];
        w[i]=w[i-16]+(rot(x,7)^rot(x,18)^(x>>3))+w[i-7]+(rot(y,17)^rot(y,19)^(y>>10));
    }
    for (unsigned i=0;i<64;++i) {
        const uint32_t t=v+(rot(e,6)^rot(e,11)^rot(e,25))+((e&f)^(~e&g))+k[i]+w[i];
        const uint32_t u=(rot(a,2)^rot(a,13)^rot(a,22))+((a&b)^(a&c)^(b&c));
        v=g;g=f;f=e;e=d+t;d=c;c=b;b=a;a=t+u;
    }
    h[0]+=a;h[1]+=b;h[2]+=c;h[3]+=d;h[4]+=e;h[5]+=f;h[6]+=g;h[7]+=v;
}

static bool same_digest(const unsigned char *data,uint32_t n,const unsigned char digest[32])
{
    if (n&63u) return false; /* Every accepted tiled RGBA8 page is whole blocks. */
    uint32_t h[]={0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,
                  0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
    for (uint32_t i=0;i<n;i+=64u) sha_block(h,data+i);
    const uint32_t bits=n*8u;
    unsigned char end[64]={0x80};
    for (unsigned i=0;i<4;++i) end[63u-i]=(unsigned char)(bits>>(8u*i));
    sha_block(h,end);
    for (unsigned i=0;i<8;++i) if (h[i]!=get32(digest+4u*i)) return false;
    return true;
}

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
                !same_digest(a->scratch,r->bytes,r->digest))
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
