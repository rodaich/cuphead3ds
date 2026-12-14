#include "cuphead_opening_submit_cpu.h"
#include <assert.h>
#include <string.h>

static CupOpeningSubmitCpu backend;
static CupOpeningMaterial numeric;
static unsigned char source,destination,material,grain;
static uint32_t generation=7,epoch=9;
static unsigned captures,views,publishes,mode;
static const uint8_t input_pixel[]={11,22,33,255},grain_pixel[]={44,55,66,255};
static const CupOpeningMip mip[]={ {input_pixel,4,4,1,1},{grain_pixel,4,4,1,1} };
static uint8_t scratch[8],target[8];
static const uint32_t ia[4][4]={
    {0xbf800000,0x3f800000,0,0x3f800000},
    {0x3f800000,0x3f800000,0,0x3f800000},
    {0xbf800000,0xbf800000,0,0x3f800000},
    {0x3f800000,0xbf800000,0,0x3f800000}
};
static const uint32_t color[]={0x3f800000};

uint32_t cup_rt_generation(void) { return generation; }

static int vertex(const uint32_t *in,const uint32_t *c,CupOpeningFragmentSample sample,
                  void *ctx,uint32_t out[4]) {
    (void)c;(void)sample;(void)ctx;
    memcpy(out,in,16);
    return 1;
}
static int fragment(const uint32_t *in,const uint32_t *c,CupOpeningFragmentSample sample,
                    void *ctx,uint32_t out[4]) {
    (void)in;
    uint32_t fx[4];
    if (mode==7) { ++generation; mode=0; }
    if (c!=color || !sample(ctx,0,4,5,0.5f,0.5f,out) ||
        !sample(ctx,1,7,6,0.5f,0.5f,fx)) return 0;
    out[1]=fx[0];
    out[2]=c[0];
    return 1;
}
const CupOpeningFragmentPass cup_original_opening_cpu_vertices[3]={
    [1]={.varying_count=4,.eval=vertex}
};
const CupOpeningFragmentPass cup_original_opening_fragments[3]={
    [1]={.constant_count=1,.eval=fragment}
};
static const CupOpeningSampleRoute sites[]={
    {"src",4,5,CUP_OPENING_SOURCE},{"grain",7,6,CUP_OPENING_MATERIAL}
};
const CupOpeningSampleProgram cup_original_opening_sample_programs[3]={ [1]={sites,2} };

static int active(void *ctx,const CupOpeningCpuTicket *t) {
    return ctx==&backend && t->generation==generation && t->epoch==epoch && t->frame==20 &&
           t->pass==1 && t->source==&source && t->destination==&destination && t->material==&material;
}
static int capture(void *ctx,const CupOpeningCpuTicket *t,const CupOpeningMaterial *n,
                   CupOpeningCpuDraw *out) {
    assert(active(ctx,t) && n==&numeric && backend.busy);
    ++captures;
    assert(!cup_opening_submit_cpu(ctx,generation,epoch,&source,&destination,&material,1,n));
    *out=(CupOpeningCpuDraw){
        .vertices={.corner_inputs={ia[0],ia[1],ia[2],ia[3]},.input_count=4},
        .fragment_constants=color,.fragment_count=1,.proof=CUP_OPENING_CPU_STATE,
        .scratch={scratch,2,1,8,8}
    };
    if (mode==1) out->proof &= ~CUP_OPENING_CPU_NO_OUTPUT_TESTS;
    if (mode==2) out->vertices.corner_inputs[3]=ia[1];
    if (mode==3) ++backend.frame;
    if (mode==6) out->fragment_count=0;
    return 1;
}
static int resolve(void *ctx,const CupOpeningCpuTicket *t,const char *name,
                   const unsigned char **out) {
    assert(active(ctx,t) && strcmp(name,"grain")==0);
    if (mode==4) return 0;
    *out=&grain;
    return 1;
}
static int view(void *ctx,const CupOpeningCpuTicket *t,const CupOpeningSampleRoute *route,
                const unsigned char *tex,CupOpeningSampler *out) {
    assert(active(ctx,t));
    unsigned fx=route->role==CUP_OPENING_MATERIAL;
    assert(tex==(fx ? &grain : &source));
    ++views;
    *out=(CupOpeningSampler){mip+fx,1,CUP_OPENING_CLAMP,CUP_OPENING_CLAMP,
                            CUP_OPENING_POINT,CUP_OPENING_POINT,CUP_OPENING_POINT};
    if (fx && mode==5) out->mag_filter=CUP_OPENING_LINEAR;
    return 1;
}
static int publish(void *ctx,const CupOpeningCpuTicket *t,const CupOpeningRasterSurface *d) {
    assert(active(ctx,t) && d->rgba==scratch && d->bytes==sizeof scratch);
    ++publishes;
    memcpy(target,d->rgba,d->bytes);
    return 1;
}
int main(void) {
    backend=(CupOpeningSubmitCpu){.context=&backend,.frame=20,.active=active,.capture=capture,
                                 .material_texture=resolve,.view=view,.publish=publish};
    numeric=(CupOpeningMaterial){.material=&material,.generation=7,.epoch=9,.sealed=1};
    assert(!cup_opening_submit_cpu(&backend,7,8,&source,&destination,&material,1,&numeric));
    assert(!captures);
    for (unsigned i=1;i<=7;i++) {
        mode=i;
        assert(!cup_opening_submit_cpu(&backend,7,9,&source,&destination,&material,1,&numeric));
        assert(!publishes && !target[0] && !backend.busy);
        backend.frame=20;
        generation=7;
    }
    mode=0;
    assert(cup_opening_submit_cpu(&backend,7,9,&source,&destination,&material,1,&numeric));
    const uint8_t expected[]={11,44,255,255,11,44,255,255};
    assert(captures==8 && views>=2 && publishes==1 && !backend.busy &&
           memcmp(target,expected,sizeof target)==0);
    return 0;
}
