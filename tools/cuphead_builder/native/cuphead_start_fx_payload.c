#include "cuphead_start_fx_payload.h"
#include "cuphead_object_arena.h"
#include "cuphead_sha256.h"

static int same_hash(const char *a,const char *b)
{
    if (!a || !b) return 0;
    for (uint32_t i=0;i<64u;++i) {
        const char c=a[i];
        if ((!((c>='0' && c<='9') || (c>='a' && c<='f'))) || c!=b[i]) return 0;
    }
    return !a[64] && !b[64];
}

static int live(const CupStartFxPayload *s)
{
    return s && s->owner==s && s->generation==cup_rt_generation() && !s->busy;
}

static int open_input(void *ctx,const char *expected)
{
    CupStartFxPayload *s=ctx;
    if (!live(s) || !same_hash(s->catalog->bundle_sha256,expected)) return 0;
    uint32_t bytes=0;
    s->busy=1;
    const int ok=s->io.size(s->io.context,&bytes);
    s->busy=0;
    s->opened=(uint8_t)(ok && bytes==s->catalog->bytes && s->generation==cup_rt_generation());
    return s->opened;
}

static int get_input(void *ctx,const CupStartFxTextureId *id,unsigned char **out)
{
    CupStartFxPayload *s=ctx;
    if (!live(s) || !s->opened || !id || !out) return 0;
    for (uint32_t slot=0;slot<s->plan->count;++slot) {
        if (s->plan->order+slot!=id) continue;
        unsigned char *p=s->wrappers[slot];
        if (!p) {
            p=cup_rt_new(CUP_START_FX_TEXTURE,4u);
            if (!p) return 0;
            s->wrappers[slot]=p;
        }
        if (!cup_rt_matches_payload(p,CUP_START_FX_TEXTURE,4u)) return 0;
        *out=p;
        return 1;
    }
    return 0;
}

int cup_start_fx_payload_bind(CupStartFxPayload *s,uint32_t g,
    const CupStartFxTexturePlan *plan,const CupStartFxPayloadCatalog *catalog,
    const CupStartFxPayloadIO *io,unsigned char **wrappers,uint32_t capacity,
    CupStartFxTextureInput *out)
{
    if (!s || s->owner || s->busy || !g || g!=cup_rt_generation() ||
        !plan || !plan->order || !plan->count || plan->count>CUP_START_FX_ORDER_MAX ||
        !catalog || !catalog->rows || catalog->count!=plan->count ||
        !same_hash(plan->bundle_sha256,catalog->bundle_sha256) || !io || !io->size || !io->read ||
        !out || !wrappers || capacity<plan->count) return 0;
    uint32_t end=0;
    for (uint32_t i=0;i<plan->count;++i) {
        const CupStartFxPayloadRow *r=catalog->rows+i;
        if (r->offset!=end || !r->bytes || r->base_bytes>r->bytes ||
            (!r->base_bytes)!=(r->format==29u) ||
            r->bytes>CUP_START_FX_PAYLOAD_MAX-end || wrappers[i]) return 0;
        end+=r->bytes;
    }
    if (end!=catalog->bytes) return 0;
    *s=(CupStartFxPayload){s,plan,catalog,*io,wrappers,g,0,0};
    *out=(CupStartFxTextureInput){s,open_input,get_input};
    return 1;
}

int cup_start_fx_payload_texture_index(const CupStartFxPayload *s,const unsigned char *texture,uint32_t *out)
{
    if (!live(s) || !s->opened || !out || !cup_rt_matches_payload(texture,CUP_START_FX_TEXTURE,4u)) return 0;
    for (uint32_t i=0;i<s->plan->count;++i) {
        if (s->wrappers[i]!=texture) continue;
        *out=i;
        return 1;
    }
    return 0;
}

static CupStartFxEncodedInfo row_info(const CupStartFxPayload *s,uint32_t i)
{
    const CupStartFxTextureId *id=s->plan->order+i;
    const CupStartFxPayloadRow *r=s->catalog->rows+i;
    return (CupStartFxEncodedInfo){id->width,id->height,id->mips,r->format,r->bytes,r->base_bytes};
}

int cup_start_fx_payload_info(const CupStartFxPayload *s,const unsigned char *texture,
    CupStartFxEncodedInfo *out)
{
    uint32_t i=0;
    if (!out || !cup_start_fx_payload_texture_index(s,texture,&i)) return 0;
    *out=row_info(s,i);
    return 1;
}

int cup_start_fx_payload_read(CupStartFxPayload *s,const unsigned char *texture,
    void *scratch,uint32_t n,CupStartFxEncodedInfo *out)
{
    uint32_t i=0;
    if (!scratch || !out || !cup_start_fx_payload_texture_index(s,texture,&i)) return 0;
    const CupStartFxPayloadRow *r=s->catalog->rows+i;
    if (n<r->bytes) return 0;
    s->busy=1;
    const int ok=s->io.read(s->io.context,r->offset,scratch,r->bytes);
    s->busy=0;
    if (!ok || s->generation!=cup_rt_generation() ||
        !cup_sha256_matches(scratch,r->bytes,r->digest)) return 0;
    *out=row_info(s,i);
    return 1;
}
