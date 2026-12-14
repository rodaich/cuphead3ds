#include "cuphead_opening_sampler.h"
#include <math.h>

/* D3D11_RESOURCE address semantics and normalized texel centers. This
 * reference performs interpolation in FP32, not D3D hardware fixed-point. */
static int mode(uint8_t m) {
    return m==CUP_OPENING_WRAP || m==CUP_OPENING_MIRROR ||
           m==CUP_OPENING_CLAMP || m==CUP_OPENING_MIRROR_ONCE;
}
static int filter(uint8_t f) { return f==CUP_OPENING_POINT || f==CUP_OPENING_LINEAR; }
static int valid(const CupOpeningMip *m) {
    return m->pixels && m->width && m->width<=16384 && m->height && m->height<=16384 &&
           m->stride >= 4u*m->width && m->bytes >= 4u*m->width &&
           (m->height-1u) <= (m->bytes-4u*m->width)/m->stride;
}
static float reduce(float coord,uint8_t m) {
    if (m==CUP_OPENING_WRAP) {
        const float frac=coord-floorf(coord);
        return frac==1.f ? 0x1.fffffep-1f : frac;
    }
    if (m==CUP_OPENING_MIRROR) {
        const float p=coord-2.f*floorf(coord*0.5f);
        return p>1.f ? 2.f-p : p;
    }
    if (m==CUP_OPENING_MIRROR_ONCE) coord=fabsf(coord);
    return coord<0.f ? 0.f : coord>1.f ? 1.f : coord;
}
static uint32_t resolve(int i,uint32_t n,uint8_t m) {
    if (i<0) return m==CUP_OPENING_WRAP ? n-1u : 0u;
    if ((uint32_t)i>=n) return m==CUP_OPENING_WRAP ? 0u : n-1u;
    return (uint32_t)i;
}
static const uint8_t *texel(const CupOpeningMip *m,int x,int y,uint8_t wu,uint8_t wv) {
    return m->pixels+resolve(y,m->height,wv)*m->stride+4*resolve(x,m->width,wu);
}
static float lerp(float a,float b,float t) { return a+(b-a)*t; }
static void sample(const CupOpeningMip *m,uint8_t wu,uint8_t wv,uint8_t f,
                   float u,float v,float out[4]) {
    float x=u*m->width,y=v*m->height;
    const float unorm=1.f/255.f;
    if (f==CUP_OPENING_POINT) {
        const uint8_t *p=texel(m,(int)x,(int)y,wu,wv);
        for (unsigned k=0;k<4;k++) out[k]=p[k]*unorm;
        return;
    }
    x-=0.5f;y-=0.5f;
    int i=(int)floorf(x),j=(int)floorf(y);
    const uint8_t *a=texel(m,i,j,wu,wv),*b=texel(m,i+1,j,wu,wv),
                  *c=texel(m,i,j+1,wu,wv),*d=texel(m,i+1,j+1,wu,wv);
    for (unsigned k=0;k<4;k++)
        out[k]=lerp(lerp(a[k],b[k],x-i),lerp(c[k],d[k],x-i),y-j)*unorm;
}

int cup_opening_sample_rgba8(const CupOpeningSampler *s,float u,float v,float lod,
                             uint32_t magnify,uint32_t rgba[4]) {
    if (!s || !rgba || !s->mips || !s->count || s->count>15 || magnify>1 ||
        !isfinite(u) || !isfinite(v) || !isfinite(lod) ||
        !mode(s->wrap_u) || !mode(s->wrap_v) || !filter(s->min_filter) ||
        !filter(s->mag_filter) || !filter(s->mip_filter)) return 0;
    u=reduce(u,s->wrap_u);v=reduce(v,s->wrap_v);
    if (!(u>=0.f && u<=1.f && v>=0.f && v<=1.f)) return 0;
    const unsigned last=s->count-1u;
    lod=lod<0.f ? 0.f : lod>last ? (float)last : lod;
    const uint8_t f=magnify ? s->mag_filter : s->min_filter;
    unsigned level=s->mip_filter==CUP_OPENING_POINT ? (unsigned)(lod+0.5f) : (unsigned)lod;
    if (!valid(&s->mips[level])) return 0;
    float draft[4];
    sample(&s->mips[level],s->wrap_u,s->wrap_v,f,u,v,draft);
    if (s->mip_filter==CUP_OPENING_LINEAR && level<last && lod>(float)level) {
        const CupOpeningMip *a=&s->mips[level],*b=&s->mips[level+1u];
        if (!valid(b) || b->width!=(a->width>1 ? a->width/2u : 1u) ||
            b->height!=(a->height>1 ? a->height/2u : 1u)) return 0;
        float next[4];
        sample(b,s->wrap_u,s->wrap_v,f,u,v,next);
        for (unsigned k=0;k<4;k++) draft[k]=lerp(draft[k],next[k],lod-level);
    }
    for (unsigned k=0;k<4;k++) {
        union { float f; uint32_t bits; } vword={.f=draft[k]};
        rgba[k]=vword.bits;
    }
    return 1;
}

int cup_opening_sample_bound(void *ctx,uint32_t site,uint32_t texture,uint32_t sampler,
                             float u,float v,uint32_t rgba[4]) {
    const CupOpeningBoundSampler *s=ctx;
    if (!s || !s->sites || !s->lod || site>=s->count || !rgba ||
        !isfinite(u) || !isfinite(v)) return 0;
    const CupOpeningSampleSite *b=&s->sites[site];
    if (b->texture!=texture || b->sampler!=sampler) return 0;
    float lod=NAN;
    uint32_t magnify=2;
    return s->lod(s->context,site,u,v,&lod,&magnify)==1 &&
           cup_opening_sample_rgba8(&b->view,u,v,lod,magnify,rgba);
}
