#include "cuphead_opening_quad_vertices.h"
#include <stddef.h>

static float fl(uint32_t x) {
    union { uint32_t u;float f;} v={.u=x}; return v.f;
}

int cup_opening_eval_blit_vertices(uint32_t pass,const CupOpeningBlitVertexInputs *in,
                                   CupOpeningBlitVaryings *out) {
    if (pass>=3 || !in || !out) return 0;
    const CupOpeningFragmentPass *v=&cup_original_opening_cpu_vertices[pass];
    const CupOpeningFragmentPass *p=&cup_original_opening_fragments[pass];
    if (!v->eval || !p->eval || p->varying_count>CUP_OPENING_RASTER_WORDS ||
        in->input_count!=v->varying_count || in->constant_count!=v->constant_count ||
        (v->constant_count && !in->constants)) return 0;
    CupOpeningBlitVaryings draft={.count=p->varying_count};
    uint32_t common_w=0;
    for (unsigned k=0;k<4;k++) {
        uint32_t r[4+CUP_OPENING_RASTER_WORDS];
        if ((v->varying_count && !in->corner_inputs[k]) ||
            v->eval(in->corner_inputs[k],in->constants,NULL,NULL,r)!=1) return 0;
        const float w=fl(r[3]),z=fl(r[2]);
        if ((r[3]&0x7f800000u)==0x7f800000u || w<=0.f || (k && r[3]!=common_w) ||
            !(z>=0.f && z<=w) || fl(r[0])!=((k&1u) ? w : -w) ||
            fl(r[1])!=((k&2u) ? -w : w)) return 0;
        common_w=r[3];
        for (unsigned i=0;i<draft.count;i++) draft.corners[k][i]=r[4+i];
    }
    *out=draft;
    return 1;
}


int cup_opening_eval_blit_program(const CupOpeningFragmentPass *v,const CupOpeningFragmentPass *p,
    const CupOpeningBlitTopology *in,
    const uint32_t *constants,uint32_t constant_count,CupOpeningRasterGeometry *out) {
    if (!v || !p || !in || !out || in->vertex_count<4u || in->vertex_count>6u) return 0;
    if (!v->eval || !p->eval || p->varying_count>CUP_OPENING_RASTER_WORDS ||
        in->input_count!=v->varying_count || constant_count!=v->constant_count ||
        (constant_count && !constants)) return 0;
    CupOpeningRasterGeometry draft={.varyings={.count=p->varying_count}};
    uint32_t positions=0,used=0,common_w=0,depth[4]={0},masks[2]={0};
    for (uint32_t i=0;i<6u;++i) {
        const uint32_t j=in->triangles[i];
        uint32_t r[4+CUP_OPENING_RASTER_WORDS];
        if (j>=in->vertex_count || (v->varying_count && !in->vertices[j]) ||
            v->eval(in->vertices[j],constants,NULL,NULL,r)!=1) return 0;
        const float x=fl(r[0]),y=fl(r[1]),z=fl(r[2]),w=fl(r[3]);
        if ((r[3]&0x7f800000u)==0x7f800000u || w<=0.f || (i && r[3]!=common_w) ||
            !(z>=0.f && z<=w) || (x!=w && x!=-w) || (y!=w && y!=-w)) return 0;
        const unsigned k=(x==w ? 1u : 0u)|(y==-w ? 2u : 0u);
        const uint32_t bit=1u<<k;
        if (masks[i/3u]&bit) return 0;
        if ((positions&bit) && depth[k]!=r[2]) return 0;
        for (uint32_t a=0;a<draft.varyings.count;++a) {
            uint32_t *slot=draft.varyings.corners[k]+a;
            if ((positions&bit) && *slot!=r[4u+a]) return 0;
            *slot=r[4u+a];
        }
        masks[i/3u]|=bit;
        positions|=bit;
        used|=1u<<j;
        common_w=r[3];
        depth[k]=r[2];
    }
    if (positions!=15u || used!=(1u<<in->vertex_count)-1u) return 0;
    if ((masks[0]==7u && masks[1]==14u) || (masks[0]==14u && masks[1]==7u))
        draft.diagonal=0;
    else if ((masks[0]==11u && masks[1]==13u) || (masks[0]==13u && masks[1]==11u))
        draft.diagonal=1;
    else return 0;
    *out=draft;
    return 1;
}

int cup_opening_eval_blit_ia(uint32_t pass,const CupOpeningBlitTopology *in,
    const uint32_t *constants,uint32_t constant_count,CupOpeningRasterGeometry *out)
{
    return pass<3u && cup_opening_eval_blit_program(&cup_original_opening_cpu_vertices[pass],
        &cup_original_opening_fragments[pass],in,constants,constant_count,out);
}
