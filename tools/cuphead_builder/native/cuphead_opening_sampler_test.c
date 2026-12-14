#include "cuphead_opening_sampler.h"
#include <assert.h>
#include <math.h>

static float f(uint32_t u) { union{uint32_t u;float f;} v={.u=u}; return v.f; }
static unsigned called;
static int lod(void *ctx,uint32_t site,float u,float v,float *value,uint32_t *mag) {
    assert(!ctx && site==0 && u==0.25f && v==0.25f);
    called++;
    *value=0.5f;*mag=0;return 1;
}

int main(void) {
    static const uint8_t image[]={
        255,0,0,255, 0,255,0,255, 42,42,42,42,
        0,0,255,255, 255,255,255,255
    };
    static const uint8_t lower[]={0,0,0,255};
    CupOpeningMip mips[]={{image,sizeof image,12,2,2},{lower,4,4,1,1}};
    CupOpeningSampler s={mips,2,CUP_OPENING_CLAMP,CUP_OPENING_CLAMP,
                         CUP_OPENING_POINT,CUP_OPENING_LINEAR,CUP_OPENING_LINEAR};
    uint32_t o[4];
    assert(cup_opening_sample_rgba8(&s,0.25f,0.75f,0.f,0,o));
    assert(f(o[0])==0.f && f(o[1])==0.f && f(o[2])==1.f && f(o[3])==1.f);
    assert(cup_opening_sample_rgba8(&s,0.5f,0.5f,0.f,1,o));
    assert(f(o[0])==0.5f && f(o[1])==0.5f && f(o[2])==0.5f);
    assert(cup_opening_sample_rgba8(&s,0.f,0.25f,0.f,1,o));
    assert(f(o[0])==1.f && f(o[1])==0.f);
    s.wrap_u=CUP_OPENING_WRAP;
    assert(cup_opening_sample_rgba8(&s,0.f,0.25f,0.f,1,o));
    assert(f(o[0])==0.5f && f(o[1])==0.5f);
    assert(cup_opening_sample_rgba8(&s,-0.25f,0.25f,0.f,0,o) && f(o[1])==1.f);
    assert(cup_opening_sample_rgba8(&s,-1.0e-20f,0.25f,0.f,0,o) && f(o[1])==1.f);
    s.wrap_u=CUP_OPENING_MIRROR;
    assert(cup_opening_sample_rgba8(&s,-0.25f,0.25f,0.f,0,o) && f(o[0])==1.f);
    assert(cup_opening_sample_rgba8(&s,1.25f,0.25f,0.f,0,o) && f(o[1])==1.f);
    s.wrap_u=CUP_OPENING_MIRROR_ONCE;
    assert(cup_opening_sample_rgba8(&s,-1.5f,0.25f,0.f,0,o) && f(o[1])==1.f);
    CupOpeningSampleSite route={s,4,7};
    CupOpeningBoundSampler context={&route,1,0,lod};
    assert(!cup_opening_sample_bound(&context,0,5,7,0.25f,0.25f,o) && called==0);
    assert(cup_opening_sample_bound(&context,0,4,7,0.25f,0.25f,o) && called==1);
    assert(f(o[0])==0.5f && f(o[3])==1.f);
    mips[1].bytes=3;o[0]=42;
    assert(!cup_opening_sample_bound(&context,0,4,7,0.25f,0.25f,o) && o[0]==42);
    assert(!cup_opening_sample_rgba8(&s,NAN,0,0,0,o) && o[0]==42);
    return 0;
}
