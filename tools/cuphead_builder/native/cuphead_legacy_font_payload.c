#include "cuphead_legacy_font_payload.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#include "cuphead_sha256.h"

int cup_legacy_font_bind(CupLegacyFontSource *s,uint32_t g,const CupLegacyFontRow *rows,void *ctx,
                         int (*read)(void *,uint32_t,void *,uint32_t))
{
    if (!s || s->owner || s->busy || s->generation || !g || g!=cup_rt_generation() || !rows || !read)
        return 0;
    uint32_t total=0;
    for (uint32_t i=0;i<CUP_LEGACY_FONT_COUNT;++i) {
        const CupLegacyFontRow *r=rows+i;
        if (!r->bundle || !r->asset || !r->bundle_length || r->bundle_length>160u ||
            !r->asset_length || r->asset_length>512u || r->bytes<12u ||
            r->bytes>CUP_LEGACY_FONT_MAX_BYTES || r->bytes>(80u<<20)-total)
            return 0;
        total+=r->bytes;
    }
    s->rows=rows;
    s->read=read;
    s->io_context=ctx;
    s->generation=g;
    s->owner=s;
    return 1;
}

static int string_is(const unsigned char *p,const uint16_t *units,uint32_t n)
{
    uint32_t actual=0;
    if (!cup_rt_string_length(p,&actual) || actual!=n) return 0;
    for (uint32_t i=0;i<n;++i) {
        uint16_t x=0;
        if (!cup_rt_string_char_at(p,i,&x) || x!=units[i]) return 0;
    }
    return 1;
}

int cup_legacy_font_read(CupLegacyFontSource *s,uint32_t ordinal,const unsigned char *bundle,
                         const unsigned char *asset,void *scratch,uint32_t capacity,uint32_t *bytes)
{
    if (!s || s->owner!=s || s->busy || s->generation!=cup_rt_generation() || !ordinal ||
        ordinal>CUP_LEGACY_FONT_COUNT || !scratch || !bytes)
        return 0;
    const CupLegacyFontRow *r=s->rows+ordinal-1u;
    if (capacity<r->bytes || !string_is(bundle,r->bundle,r->bundle_length) ||
        !string_is(asset,r->asset,r->asset_length))
        return 0;
    uintptr_t p=(uintptr_t)scratch,out=(uintptr_t)bytes;
    if (p>UINTPTR_MAX-r->bytes || out>UINTPTR_MAX-sizeof(*bytes) ||
        (out<p+r->bytes && p<out+sizeof(*bytes)))
        return 0;
    s->busy=1u;
    int ok=s->read(s->io_context,ordinal,scratch,r->bytes);
    s->busy=0u;
    if (ok!=1 || s->generation!=cup_rt_generation() ||
        !cup_sha256_matches(scratch,r->bytes,r->sha256))
        return 0;
    *bytes=r->bytes;
    return 1;
}
