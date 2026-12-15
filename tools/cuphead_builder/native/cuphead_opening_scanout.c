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
