#include "cuphead_opening_raster.h"

typedef union {float f;uint32_t w;} Word;
static float fl(uint32_t w) { Word x={.w=w}; return x.f; }
static int finite_word(uint32_t w) { return (w&0x7f800000u)!=0x7f800000u; }

static int overlap(const void *p,size_t n,const void *q,size_t m) {
    const uintptr_t a=(uintptr_t)p,b=(uintptr_t)q;
    return n && m && (a<=b ? b-a<n : a-b<m);
}
static int lod0(void *context,uint32_t site,float u,float v,float *lod,uint32_t *mag) {
    (void)context;(void)site;(void)u;(void)v;
    *lod=0.f;*mag=0;
    return 1;
}
static uint8_t unorm(float x) {
    if (x<=0.f) return 0;
    if (x>=1.f) return 255;
    const double scaled=(double)x*255.;
    unsigned n=(unsigned)scaled;
    const double frac=scaled-n;
    return (uint8_t)(n+(frac>0.5 || (frac==0.5 && (n&1u))));
}
static void weights(unsigned diagonal,float u,float v,float w[4]) {
    if (diagonal) {
        if (u>=v) { w[0]=1.f-u;w[1]=u-v;w[2]=0.f;w[3]=v; }
        else { w[0]=1.f-v;w[1]=0.f;w[2]=v-u;w[3]=u; }
    } else {
        if (u+v<=1.f) { w[0]=1.f-u-v;w[1]=u;w[2]=v;w[3]=0.f; }
        else { w[0]=0.f;w[1]=1.f-v;w[2]=1.f-u;w[3]=u+v-1.f; }
    }
}
int cup_opening_raster_quad_masked(const CupOpeningFragmentPass *pass,const CupOpeningScreenQuad *quad,
    const CupOpeningPreparedSamples *textures,uint32_t epoch,CupOpeningRasterSurface *dst,
    uint32_t write_mask,const CupOpeningRasterPrior *prior) {
    if (!pass || !pass->eval || !quad || !dst || !dst->rgba || !textures ||
        !epoch || epoch!=textures->epoch || textures->count>CUP_OPENING_MAX_SITES ||
        quad->diagonal>1 || quad->varying_count!=pass->varying_count ||
        quad->constant_count!=pass->constant_count || quad->varying_count>CUP_OPENING_RASTER_WORDS ||
        quad->constant_count>CUP_OPENING_RASTER_WORDS || !dst->width || !dst->height ||
        dst->width>1024 || dst->height>1024 || dst->stride<4u*dst->width ||
        dst->bytes<4u*dst->width || dst->height-1u>(dst->bytes-4u*dst->width)/dst->stride ||
        (quad->constant_count && (!quad->constants ||
         overlap(quad->constants,4u*quad->constant_count,dst->rgba,dst->bytes))))
        return 0;
    if (!write_mask || write_mask>15u ||
        (write_mask!=15u && (!prior || !prior->rgba || prior->epoch!=epoch ||
         prior->width!=dst->width || prior->height!=dst->height ||
         prior->stride<4u*prior->width || prior->bytes<4u*prior->width ||
         prior->height-1u>(prior->bytes-4u*prior->width)/prior->stride ||
         overlap(prior,sizeof *prior,dst->rgba,dst->bytes) ||
         overlap(prior->rgba,prior->bytes,dst->rgba,dst->bytes)))) return 0;
    if (overlap(pass,sizeof *pass,dst->rgba,dst->bytes) ||
        overlap(quad,sizeof *quad,dst->rgba,dst->bytes) ||
        overlap(dst,sizeof *dst,dst->rgba,dst->bytes) ||
        overlap(textures,sizeof *textures,dst->rgba,dst->bytes))
        return 0;
    for (unsigned k=0;k<4;k++) {
        if (quad->varying_count && (!quad->corners[k] ||
            overlap(quad->corners[k],4u*quad->varying_count,dst->rgba,dst->bytes))) return 0;
        for (unsigned j=0;j<quad->varying_count;j++)
            if (!finite_word(quad->corners[k][j])) return 0;
    }
    for (unsigned i=0;i<textures->count;i++) {
        const CupOpeningSampler *s=&textures->sites[i].view;
        if (s->count!=1 || s->min_filter!=s->mag_filter || !s->mips ||
            overlap(s->mips,sizeof *s->mips,dst->rgba,dst->bytes) ||
            overlap(s->mips[0].pixels,s->mips[0].bytes,dst->rgba,dst->bytes)) return 0;
    }
    CupOpeningBoundSampler sample={.sites=textures->sites,.count=textures->count,.lod=lod0};
    const float sx=1.f/dst->width,sy=1.f/dst->height;
    for (uint32_t y=0;y<dst->height;y++)
        for (uint32_t x=0;x<dst->width;x++) {
            uint32_t in[CUP_OPENING_RASTER_WORDS],rgba[4];
            float w[4];
            weights(quad->diagonal,(x+0.5f)*sx,(y+0.5f)*sy,w);
            for (unsigned i=0;i<quad->varying_count;i++) {
                uint32_t bits[4];
                for (unsigned j=0;j<4;j++) bits[j]=quad->corners[j][i];
                if (bits[0]==bits[1] && bits[1]==bits[2] && bits[2]==bits[3]) in[i]=bits[0];
                else {
                    Word p={.f=fl(bits[0])*w[0]+fl(bits[1])*w[1]+fl(bits[2])*w[2]+fl(bits[3])*w[3]};
                    in[i]=p.w;
                }
            }
            if (pass->eval(in,quad->constants,cup_opening_sample_bound,&sample,rgba)!=1) return 0;
            uint8_t *out=dst->rgba+(size_t)y*dst->stride+4u*x;
            const uint8_t *old=write_mask==15u ? 0 : prior->rgba+(size_t)y*prior->stride+4u*x;
            for (unsigned i=0;i<4;i++) {
                if (!(write_mask&(1u<<i))) {
                    out[i]=old[i];
                    continue;
                }
                if (!finite_word(rgba[i])) return 0;
                out[i]=unorm(fl(rgba[i]));
            }
        }
    return 1;
}


int cup_opening_raster_quad(const CupOpeningFragmentPass *pass,const CupOpeningScreenQuad *quad,
    const CupOpeningPreparedSamples *textures,uint32_t epoch,CupOpeningRasterSurface *dst) {
    return cup_opening_raster_quad_masked(pass,quad,textures,epoch,dst,15u,0);
}
