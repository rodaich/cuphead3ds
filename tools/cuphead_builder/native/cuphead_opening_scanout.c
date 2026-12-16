#include "cuphead_opening_scanout.h"

int cup_opening_pack_bgr_top(const CupOpeningRasterSurface *s,uint8_t *out,size_t bytes)
{
    if (!s || !s->rgba || !out || bytes!=CUP_OPENING_SCANOUT_BYTES ||
        s->width!=CUP_OPENING_SCANOUT_W || s->height!=CUP_OPENING_SCANOUT_H ||
        s->stride<s->width*4u || (size_t)s->stride>(SIZE_MAX-s->width*4u)/(s->height-1u)) return 0;
    const size_t extent=(size_t)s->stride*(s->height-1u)+s->width*4u;
    const uintptr_t input=(uintptr_t)s->rgba,dest=(uintptr_t)out;
    if (extent>s->bytes || extent>UINTPTR_MAX-input || bytes>UINTPTR_MAX-dest ||
        (input<dest+bytes && dest<input+extent)) return 0;
    /* Keep output sequential. Reversal is only the documented panel layout,
       not the captured Unity render target or its sampled textures. */
    for (uint32_t x=0;x<s->width;++x)
        for (uint32_t y=s->height;y--!=0;) {
            const uint8_t *p=s->rgba+(size_t)y*s->stride+x*4u;
            *out++=p[2];
            *out++=p[1];
            *out++=p[0];
        }
    return 1;
}

int cup_opening_unpack_tilted_gx(const uint8_t *raw,size_t bytes,CupOpeningRasterSurface *s)
{
    if (!raw || bytes!=CUP_OPENING_SCANOUT_RGBA_BYTES || !s || !s->rgba ||
        s->width!=CUP_OPENING_SCANOUT_W || s->height!=CUP_OPENING_SCANOUT_H ||
        s->stride<s->width*4u || (size_t)s->stride>(SIZE_MAX-s->width*4u)/(s->height-1u)) return 0;
    const size_t extent=(size_t)s->stride*(s->height-1u)+s->width*4u;
    const uintptr_t input=(uintptr_t)raw,dest=(uintptr_t)s->rgba;
    if (extent>s->bytes || extent>UINTPTR_MAX-dest || bytes>UINTPTR_MAX-input ||
        (input<dest+extent && dest<input+bytes)) return 0;
    for (uint32_t y=0;y<s->height;++y) {
        const uint8_t *row=raw+(s->height-1u-y)*4u;
        uint8_t *out=s->rgba+(size_t)y*s->stride;
        for (uint32_t x=0;x<s->width;++x) {
            const uint8_t *p=row+x*s->height*4u;
            *out++=p[3]; *out++=p[2]; *out++=p[1]; *out++=p[0];
        }
    }
    return 1;
}

int cup_opening_copy_identity_rgba(const CupOpeningRasterSurface *src,CupOpeningRasterSurface *dst,
    uint32_t proof)
{
    const size_t n=CUP_OPENING_SCANOUT_RGBA_BYTES;
    if (proof!=CUP_OPENING_PLAIN_PROOF || !src || !dst || !src->rgba || !dst->rgba ||
        src->width!=CUP_OPENING_SCANOUT_W || dst->width!=src->width ||
        src->height!=CUP_OPENING_SCANOUT_H || dst->height!=src->height ||
        src->stride!=CUP_OPENING_SCANOUT_W*4u || dst->stride!=src->stride ||
        src->bytes!=n || dst->bytes!=n) return 0;
    const uintptr_t a=(uintptr_t)src->rgba,b=(uintptr_t)dst->rgba;
    if (n>UINTPTR_MAX-a || n>UINTPTR_MAX-b || (a<b+n && b<a+n)) return 0;
    __builtin_memcpy(dst->rgba,src->rgba,n);
    return 1;
}
