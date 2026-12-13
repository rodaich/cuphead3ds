#include "cuphead_start_fx_pica.h"
#include "cuphead_object_arena.h"

#define MAX_ARCHIVE_BYTES (UINT32_C(1)<<29)

static int hash_match(const char *a,const char *b)
{
    if (!a || !b) return 0;
    for (uint32_t i=0;i<64u;++i) {
        const char c=a[i];
        if ((!(c>='0' && c<='9') && !(c>='a' && c<='f')) || c!=b[i]) return 0;
    }
    return !a[64] && !b[64];
}
static int edge(uint32_t w) { return w>=8u && w<=1024u && !(w&(w-1u)); }

int cup_start_fx_pica_bind(CupStartFxPicaBinding *s,uint32_t g,const CupStartFxPayload *payload,
                          const CupStartFxPicaCatalog *catalog)
{
    if (!s || s->owner || s->generation || !g || g!=cup_rt_generation() ||
        !payload || payload->owner!=payload || payload->generation!=g || !payload->plan ||
        !payload->plan->order || !catalog || !catalog->rows || !catalog->count ||
        catalog->count>CUP_START_FX_ORDER_MAX || catalog->count!=payload->plan->count ||
        !hash_match(payload->plan->bundle_sha256,catalog->bundle_sha256)) return 0;
    uint32_t end=0;
    for (uint32_t i=0;i<catalog->count;++i) {
        const CupPicaArchiveRow *p=catalog->rows+i;
        const CupStartFxTextureId *id=payload->plan->order+i;
        if (p->key.file!=CUP_START_FX_PAGE_NAMESPACE || p->key.path_lo!=i+1u ||
            p->key.path_hi || p->key.page || p->width!=id->width || p->height!=id->height ||
            !edge(p->width) || !edge(p->height) || id->mips!=1u ||
            p->bytes!=p->width*p->height*4u || p->offset!=end ||
            p->bytes>MAX_ARCHIVE_BYTES-end) return 0;
        end+=p->bytes;
    }
    *s=(CupStartFxPicaBinding){s,payload,catalog,g};
    return 1;
}

int cup_start_fx_pica_page_key(const CupStartFxPicaBinding *s,const unsigned char *texture,CupPicaPageKey *out)
{
    uint32_t i=0;
    if (!s || s->owner!=s || !out || !s->generation || s->generation!=cup_rt_generation() ||
        !cup_start_fx_payload_texture_index(s->payload,texture,&i) || i>=s->catalog->count) return 0;
    *out=s->catalog->rows[i].key;
    return 1;
}
