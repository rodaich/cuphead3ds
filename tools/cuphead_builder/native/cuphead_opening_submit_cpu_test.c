#include "cuphead_opening_submit_cpu.h"
#include "cuphead_opening_fragment_constants.h"
#include <assert.h>
#include <string.h>

static CupOpeningSubmitCpu backend;
static CupOpeningMaterial numeric;
static unsigned char source,destination,material,grain;
static uint32_t generation=7,epoch=9;
static unsigned captures,views,publishes,mode;
static unsigned begins,ends,material_views;
static unsigned char material_scope,source_scope;
static const CupOpeningCpuTicket *sample_ticket;
static const uint8_t source_shader_digest[32]={0x85};
static const uint8_t input_pixel[]={11,22,33,255},grain_pixel[]={44,55,66,255};
static const CupOpeningMip mip[]={ {input_pixel,4,4,1,1},{grain_pixel,4,4,1,1} };
static uint8_t scratch[8],target[8];
static const uint32_t ia[4][4]={
    {0xbf800000,0x3f800000,0,0x3f800000},
    {0x3f800000,0x3f800000,0,0x3f800000},
    {0xbf800000,0xbf800000,0,0x3f800000},
    {0x3f800000,0xbf800000,0,0x3f800000}
};
static const CupOpeningFragmentWord vertex_slot[]={ {2,3,1} },fragment_slot[]={ {1,0,0} };
static const CupOpeningNamedRow vertex_named[]={ {2,3,{{0},{"unity","draw",12},{0},{0}}} };
const CupOpeningNamedPass cup_original_opening_named[3]={ [1]={vertex_named,1} };
const CupOpeningMaterialPass cup_original_opening_material_passes[3]={ {0} };
const CupOpeningMaterialKey cup_original_opening_material_keys[7]={[1]={0,0,1}};
static const CupOpeningFragmentConstant frag_named[]={ {{1,0,0},{"color","value",0},1} };
const CupOpeningFragmentConstants cup_original_opening_fragment_constants[3]={ [1]={frag_named,1} };

uint32_t cup_rt_generation(void) { return generation; }
uint32_t cup_rt_typeof(const unsigned char *object) { return object==&material ? 1u : 0u; }

static int vertex(const uint32_t *in,const uint32_t *c,CupOpeningFragmentSample sample,
                  void *ctx,uint32_t out[4]) {
    (void)sample;(void)ctx;
    if (!c || c[0]!=UINT32_C(0x80000000)) return 0;
    memcpy(out,in,16);
    return 1;
}
static int fragment(const uint32_t *in,const uint32_t *c,CupOpeningFragmentSample sample,
                    void *ctx,uint32_t out[4]) {
    (void)in;
    uint32_t fx[4];
    if (mode==7) { ++generation; mode=0; }
    if (!c || c[0]!=0x3f800000 || !sample(ctx,0,4,5,0.5f,0.5f,out) ||
        !sample(ctx,1,7,6,0.5f,0.5f,fx)) return 0;
    out[1]=fx[0];
    out[2]=c[0];
    return 1;
}
const CupOpeningFragmentPass cup_original_opening_cpu_vertices[3]={
    [1]={.constants=vertex_slot,.varying_count=4,.constant_count=1,.eval=vertex}
};
const CupOpeningFragmentPass cup_original_opening_fragments[3]={
    [1]={.constants=fragment_slot,.constant_count=1,.eval=fragment,.source_sha256=source_shader_digest}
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
    const CupOpeningCpuTicket copied=*t;
    assert(cup_opening_submit_cpu_fragment_sha256(&backend,t)==source_shader_digest);
    assert(!cup_opening_submit_cpu_fragment_sha256(&backend,&copied));
    ++generation;
    assert(!cup_opening_submit_cpu_fragment_sha256(&backend,t));
    --generation;
    assert(!cup_opening_submit_cpu(ctx,generation,epoch,&source,&destination,&material,1,n));
    *out=(CupOpeningCpuDraw){
        .ia={.vertices={ia[2],ia[0],ia[3],ia[1]},.vertex_count=4,.input_count=4,
             .triangles={0,3,2,1,3,0}},.proof=CUP_OPENING_CPU_STATE,
        .scratch={scratch,2,1,8,8}
    };
    if (mode==1) out->proof &= ~CUP_OPENING_CPU_NO_OUTPUT_TESTS;
    if (mode==2) out->ia.triangles[4]=1;
    if (mode==3) ++backend.frame;
    if (mode>=9 && mode<=13) {
        out->proof|=CUP_OPENING_CPU_MASKED_COLOR;
        out->write_mask=mode==12 ? 15u : 5u;
        out->prior=(CupOpeningRasterPrior){mode==11 ? scratch : target,2,1,8,
                                        mode==10 ? epoch-1u : epoch,mode==13 ? 7u : 8u};
    }
    return 1;
}
static int builtin(void *ctx,const CupOpeningCpuTicket *t,unsigned pixel,
                   const char *buffer,const char *variable,uint32_t off,uint32_t *out) {
    assert(active(ctx,t) && !pixel && strcmp(buffer,"unity")==0 && strcmp(variable,"draw")==0 && off==12);
    if (mode==6) return 0;
    *out=0x80000000;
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
    assert(active(ctx,t) && (!backend.begin_samples || sample_ticket==t));
    unsigned fx=route->role==CUP_OPENING_MATERIAL;
    assert(!backend.material_view || !fx);
    assert(tex==(fx ? &grain : &source));
    ++views;
    *out=(CupOpeningSampler){mip+fx,1,CUP_OPENING_CLAMP,CUP_OPENING_CLAMP,
                            CUP_OPENING_POINT,CUP_OPENING_POINT,CUP_OPENING_POINT};
    if (fx && mode==5) out->mag_filter=CUP_OPENING_LINEAR;
    return 1;
}
static int begin_samples(void *ctx,const CupOpeningCpuTicket *t) {
    assert(active(ctx,t) && backend.busy && !sample_ticket);
    ++begins;
    if (mode==14) return 0;
    sample_ticket=t;
    if (mode==16) ++backend.frame;
    return 1;
}
static int end_samples(void *ctx,const CupOpeningCpuTicket *t) {
    assert(ctx==&backend && backend.busy && sample_ticket==t);
    assert(!cup_opening_submit_cpu(ctx,generation,epoch,&source,&destination,&material,1,&numeric));
    ++ends;
    sample_ticket=0;
    if (mode==17) ++backend.frame;
    return mode!=15;
}
static int split_begin(void *ctx,const CupOpeningCpuTicket *t) {
    assert(ctx==&material_scope);
    return begin_samples(&backend,t);
}
static int split_end(void *ctx,const CupOpeningCpuTicket *t) {
    assert(ctx==&material_scope);
    return end_samples(&backend,t);
}
static int split_view(void *ctx,const CupOpeningCpuTicket *t,const CupOpeningSampleRoute *r,
                      const unsigned char *tex,CupOpeningSampler *out) {
    assert(ctx==&material_scope && sample_ticket==t && active(&backend,t));
    assert(r==sites+1 && tex==&grain);
    ++material_views;
    if (mode==18) return 0;
    *out=(CupOpeningSampler){mip+1,1,CUP_OPENING_CLAMP,CUP_OPENING_CLAMP,
                            CUP_OPENING_POINT,CUP_OPENING_POINT,CUP_OPENING_POINT};
    return 1;
}
static int split_source(void *ctx,const CupOpeningCpuTicket *t,const CupOpeningSampleRoute *r,
                        const unsigned char *tex,CupOpeningSampler *out) {
    assert(ctx==&source_scope && r==sites && tex==&source);
    if (mode==19) return 0;
    return view(&backend,t,r,tex,out);
}
static int publish(void *ctx,const CupOpeningCpuTicket *t,const CupOpeningRasterSurface *d) {
    assert(active(ctx,t) && !sample_ticket && d->rgba==scratch && d->bytes==sizeof scratch);
    ++publishes;
    memcpy(target,d->rgba,d->bytes);
    return 1;
}
static void topology(void) {
    const uint32_t constants[]={0x80000000};
    CupOpeningBlitTopology data={
        .vertices={ia[0],ia[3],ia[2],ia[0],ia[1],ia[3]},.vertex_count=6,
        .input_count=4,.triangles={0,1,2,3,4,5}
    };
    CupOpeningRasterGeometry result={0};
    assert(cup_opening_eval_blit_ia(1,&data,constants,1,&result));
    assert(result.diagonal==1);
    assert(!cup_opening_eval_blit_ia(1,&data,constants,0,&result));
    const uint32_t different_depth[]={0x3f800000,0xbf800000,0x3f000000,0x3f800000};
    data.vertices[5]=different_depth;
    assert(!cup_opening_eval_blit_ia(1,&data,constants,1,&result));
    assert(result.diagonal==1);
    data.vertices[5]=ia[2];
    assert(!cup_opening_eval_blit_ia(1,&data,constants,1,&result));
    assert(result.diagonal==1);
    data.triangles[5]=6;
    assert(!cup_opening_eval_blit_ia(1,&data,constants,1,&result));
}

int main(void) {
    topology();
    backend=(CupOpeningSubmitCpu){.context=&backend,.frame=20,.active=active,.capture=capture,
                                 .builtin=builtin,.material_texture=resolve,.view=view,.publish=publish};
    numeric=(CupOpeningMaterial){.material=&material,.generation=7,.epoch=9,.sealed=1,
                                 .keys={[1]=&material},.written=2,.values={[1]={0x3f800000}}};
    assert(!cup_opening_submit_cpu(&backend,7,8,&source,&destination,&material,1,&numeric));
    assert(!captures);
    for (unsigned i=1;i<=8;i++) {
        mode=i;
        if (mode==8) numeric.written=0;
        assert(!cup_opening_submit_cpu(&backend,7,9,&source,&destination,&material,1,&numeric));
        assert(!publishes && !target[0] && !backend.busy);
        backend.frame=20;
        generation=7;
        numeric.written=2;
    }
    mode=0;
    assert(cup_opening_submit_cpu(&backend,7,9,&source,&destination,&material,1,&numeric));
    const uint8_t expected[]={11,44,255,255,11,44,255,255};
    assert(captures==9 && views>=2 && publishes==1 && !backend.busy &&
           memcmp(target,expected,sizeof target)==0);
    const uint8_t before[]={77,78,79,80,81,82,83,84};
    memcpy(target,before,sizeof target);
    for (mode=10;mode<=13;++mode) {
        assert(!cup_opening_submit_cpu(&backend,7,9,&source,&destination,&material,1,&numeric));
        assert(publishes==1 && !backend.busy && memcmp(target,before,sizeof target)==0);
    }
    mode=9;
    assert(cup_opening_submit_cpu(&backend,7,9,&source,&destination,&material,1,&numeric));
    const uint8_t merged[]={11,78,255,80,11,82,255,84};
    assert(publishes==2 && !backend.busy && memcmp(target,merged,sizeof target)==0);
    backend.begin_samples=begin_samples;
    assert(!cup_opening_submit_cpu(&backend,7,9,&source,&destination,&material,1,&numeric));
    assert(!begins && !ends && captures==14);
    backend.end_samples=end_samples;
    const unsigned attempts[]={1,4,5,7,14,15,16,17};
    for (unsigned i=0;i<sizeof attempts/sizeof *attempts;++i) {
        mode=attempts[i];
        assert(!cup_opening_submit_cpu(&backend,7,9,&source,&destination,&material,1,&numeric));
        assert(publishes==2 && !backend.busy && !sample_ticket &&
               memcmp(target,merged,sizeof target)==0);
        generation=7;backend.frame=20;
    }
    assert(begins==7 && ends==6);
    mode=0;
    assert(cup_opening_submit_cpu(&backend,7,9,&source,&destination,&material,1,&numeric));
    assert(begins==8 && ends==7 && publishes==3 && !sample_ticket &&
           memcmp(target,expected,sizeof target)==0);
    backend.sample_context=&material_scope;
    backend.material_view=split_view;
    backend.begin_samples=0;backend.end_samples=0;
    assert(!cup_opening_submit_cpu(&backend,7,9,&source,&destination,&material,1,&numeric));
    assert(begins==8 && ends==7 && !material_views);
    backend.begin_samples=split_begin;backend.end_samples=split_end;
    memcpy(target,before,sizeof target);
    mode=18;
    assert(!cup_opening_submit_cpu(&backend,7,9,&source,&destination,&material,1,&numeric));
    assert(begins==9 && ends==8 && material_views==1 && publishes==3 &&
           !sample_ticket && memcmp(target,before,sizeof target)==0);
    mode=0;
    assert(cup_opening_submit_cpu(&backend,7,9,&source,&destination,&material,1,&numeric));
    assert(begins==10 && ends==9 && material_views==2 && publishes==4 &&
           !sample_ticket && memcmp(target,expected,sizeof target)==0);
    backend.source_context=&source_scope;
    backend.source_view=split_source;
    backend.view=0;
    mode=19;
    assert(!cup_opening_submit_cpu(&backend,7,9,&source,&destination,&material,1,&numeric));
    assert(begins==11 && ends==10 && material_views==2 && publishes==4);
    mode=0;
    assert(cup_opening_submit_cpu(&backend,7,9,&source,&destination,&material,1,&numeric));
    assert(begins==12 && ends==11 && material_views==3 && publishes==5 &&
           !sample_ticket && memcmp(target,expected,sizeof target)==0);
    assert(!backend.current && !cup_opening_submit_cpu_fragment_sha256(&backend,0));
    return 0;
}
