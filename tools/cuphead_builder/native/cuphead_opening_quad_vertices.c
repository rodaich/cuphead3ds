#include "cuphead_opening_quad_vertices.h"
#include <stddef.h>
#include <math.h>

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
        if (!isfinite(w) || w<=0.f || (k && r[3]!=common_w) ||
            !(z>=0.f && z<=w) || fl(r[0])!=((k&1u) ? w : -w) ||
            fl(r[1])!=((k&2u) ? -w : w)) return 0;
        common_w=r[3];
        for (unsigned i=0;i<draft.count;i++) draft.corners[k][i]=r[4+i];
    }
    *out=draft;
    return 1;
}
