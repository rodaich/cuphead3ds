#include "cuphead_opening_submit_cpu.h"
#include "cuphead_opening_fragment_constants.h"
#include "cuphead_opening_fx_views.h"
#include "cuphead_object_arena.h"
#include <assert.h>
#include <string.h>

static CupOpeningSubmitCpu backend;
static CupOpeningMaterial numeric;
static unsigned char source,destination,grain;
static unsigned char *material, *fx_texture;
static _Alignas(8) unsigned char arena[4096];
static uint32_t generation,epoch=9;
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

static void bind_arena(void) {
    assert(cup_rt_bind_arena(arena,sizeof arena));
    generation=cup_rt_generation();
    material=cup_rt_new(0x02000001u,4);
    assert(material);
    numeric.material=material;
    numeric.keys[1]=material;
    numeric.generation=generation;
}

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
    if (mode==7) { assert(cup_rt_bind_arena(arena,sizeof arena)); mode=0; }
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
           t->pass==1 && t->source==&source && t->destination==&destination && t->material==material;
}
static int capture(void *ctx,const CupOpeningCpuTicket *t,const CupOpeningMaterial *n,
                   CupOpeningCpuDraw *out) {
    assert(active(ctx,t) && n==&numeric && backend.busy);
    ++captures;
    const CupOpeningCpuTicket copied=*t;
    assert(cup_opening_submit_cpu_fragment_sha256(&backend,t)==source_shader_digest);
    assert(!cup_opening_submit_cpu_fragment_sha256(&backend,&copied));
    ++backend.frame;
    assert(!cup_opening_submit_cpu_fragment_sha256(&backend,t));
    --backend.frame;
    assert(!cup_opening_submit_cpu(ctx,generation,epoch,&source,&destination,material,1,n));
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
    *out=fx_texture && mode!=22 ? fx_texture : &grain;
    return 1;
}
static int view(void *ctx,const CupOpeningCpuTicket *t,const CupOpeningSampleRoute *route,
                const unsigned char *tex,CupOpeningSampler *out) {
    assert(active(ctx,t) && (!backend.begin_samples || fx_texture || sample_ticket==t));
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
    assert(!cup_opening_submit_cpu(ctx,generation,epoch,&source,&destination,material,1,&numeric));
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
    assert(ctx==(mode==24 ? (void *)&source_scope : (void *)&backend));
    assert(active(&backend,t) && !sample_ticket && d->rgba==scratch && d->bytes==sizeof scratch);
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


/* Controlled pixels only: real CPU submission, texture wrapper, archived mip
 * verification and decode. No original-game state or renderer is asserted. */
static unsigned fx_reads,output_checks;
static int checked_output(void *ctx,const CupOpeningCpuTicket *t,const CupOpeningRasterSurface *r) {
    assert(ctx==&source_scope && backend.current==t && r->rgba==scratch);
    ++output_checks;
    return mode!=25 && (mode!=26 || output_checks==1);
}
static int fx_size(void *ctx,uint32_t *out) {
    (void)ctx; *out=64; return 1;
}
static int fx_read(void *ctx,uint32_t offset,void *out,uint32_t bytes) {
    if ((offset!=0 && offset!=32) || bytes!=32) return 0;
    ++fx_reads;
    memcpy(out,(unsigned char *)ctx+offset,32);
    return 1;
}
static int fx_describe(void *ctx,const CupOpeningCpuTicket *t,const CupOpeningSampleRoute *route,
                       const unsigned char *texture,CupOpeningFxViewBinding *out) {
    assert(ctx==&backend && active(ctx,t) && route==sites+1);
    *out=(CupOpeningFxViewBinding){.route=route,.texture=texture,.first=1,.count=1,
        .width=2,.height=2,.proof=CUP_OPENING_FX_VIEW_PROOF,
        .wrap_u=CUP_OPENING_CLAMP,.wrap_v=CUP_OPENING_CLAMP,
        .min_filter=CUP_OPENING_POINT,.mag_filter=CUP_OPENING_POINT,.mip_filter=CUP_OPENING_POINT};
    return 1;
}
typedef struct { CupStartFxPayload *payload; unsigned ready; } DelayedFx;
static CupStartFxPayload *borrow_delayed(void *ctx,uint32_t gen)
{
    DelayedFx *s=ctx;
    return s->ready && s->payload->generation==gen ? s->payload : NULL;
}
static void strict_material_integration(void) {
    static const char sha[]="0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";
    const CupStartFxTextureId ids[]={{"fixture",7,4,4,2},{"fixture",8,4,4,2}};
    const CupStartFxTexturePlan plan={ids,2,sha};
    unsigned char archive[64]={[16]=0xff,[25]=0xf8,[48]=0xff,[56]=0xe0,[57]=0x07}, encoded[32], rgba[16];
    CupStartFxPayloadRow rows[2]={{0,32,16,12,{0x83,0x0d,0x35,0x59,0xf8,0x1c,0xcf,0xfc,
        0xb6,0xad,0xad,0xa1,0x96,0x63,0x7d,0x8d,
        0xdc,0x1a,0x80,0x28,0xa6,0xbe,0xb8,0x30,
        0x0f,0xb6,0x1c,0x93,0xe2,0x6b,0x67,0xaf}},
        {32,32,16,12,{0xaf,0xa5,0xdd,0x09,0x9b,0x04,0xb2,0xcb,0x54,0xeb,0x20,0xbc,0x19,0x89,0x3f,0xbf,0x08,0xe6,0x7c,0xbb,0xfd,0x1d,0x6f,0x9b,0xf4,0x28,0x0d,0x24,0x9c,0xbf,0xb1,0x9a}}};
    const CupStartFxPayloadCatalog catalog={sha,rows,2,64};
    const CupStartFxPayloadIO io={archive,fx_size,fx_read};
    CupStartFxPayload payload={0};
    CupStartFxTextureInput input={0};
    unsigned char *wrappers[2]={0},*next=0;
    assert(cup_start_fx_payload_bind(&payload,generation,&plan,&catalog,&io,wrappers,2,&input));
    assert(input.open(input.context,sha) && input.get(input.context,ids,&fx_texture) &&
        input.get(input.context,ids+1,&next) && next!=fx_texture);
    CupOpeningFxMipRule rule={1,7,6,"grain",{0x85},{.mip=1,.width=2,.height=2,
        .mip_digest={0x6e,0x01,0x53,0xa2,0xd4,0x20,0x9b,0x26,
        0xec,0x87,0x9a,0xd8,0x85,0x04,0xec,0xaf,
        0x10,0x19,0x7a,0x22,0x94,0xe9,0xf1,0x16,
        0x9e,0xb4,0xa5,0x3d,0xf5,0xc3,0xea,0x89}}};
    memcpy(rule.mip.bundle_sha256,sha,sizeof sha);
    memcpy(rule.mip.row_digest,rows[0].digest,32);
    CupOpeningFxMipRule candidates[3]={rule,rule,rule};
    candidates[0].mip.row=1;
    memcpy(candidates[0].mip.row_digest,rows[1].digest,32);
    const unsigned char next_mip[32]={0x2e,0x02,0x0f,0x21,0x58,0xe9,0x24,0x79,0x85,0xa4,0xde,0xf9,0x37,0x16,0x55,0xc6,0x55,0x9e,0x9c,0xfe,0x24,0x20,0xe4,0xec,0x3e,0xa8,0x68,0x36,0xe5,0x67,0x25,0xe1};
    memcpy(candidates[0].mip.mip_digest,next_mip,32);
    CupOpeningFxMipRule *first=&candidates[1];
    CupOpeningFxMipRules rules={candidates,2};
    DelayedFx delayed={&payload,0};
    CupOpeningFxViews adapter={.context=&backend,.describe=fx_describe,
        .payload_context=&delayed,.borrow_payload=borrow_delayed,
        .encoded=encoded,.rgba=rgba,.encoded_capacity=sizeof encoded,.rgba_capacity=sizeof rgba,
        .rules=&rules,.require_catalog=1};
    backend=(CupOpeningSubmitCpu){.context=&backend,.frame=20,.active=active,.capture=capture,
        .builtin=builtin,.material_texture=resolve,.view=view,.publish=publish};
    assert(cup_opening_fx_views_attach(&adapter,&backend));
    assert(!cup_opening_submit_cpu(&backend,generation,epoch,&source,&destination,material,1,&numeric));
    assert(!adapter.draw_payload && !adapter.ticket_address && !fx_reads);
    delayed.ready=1;
    adapter.rules=0;
    assert(!cup_opening_submit_cpu(&backend,generation,epoch,&source,&destination,material,1,&numeric));
    assert(!adapter.busy && !backend.current && !fx_reads);
    adapter.rules=&rules;
    const unsigned old_count=publishes;
    const uint8_t before[]={1,2,3,4,5,6,7,8};
    memcpy(target,before,sizeof target);
    for (mode=20;mode<=23;++mode) {
        if (mode==20) first->shader_sha256[0]^=1u;
        if (mode==21) first->mip.mip_digest[0]^=1u;
        if (mode==23) archive[0]^=1u;
        assert(!cup_opening_submit_cpu(&backend,generation,epoch,&source,&destination,material,1,&numeric));
        assert(!adapter.busy && !adapter.ticket_address && !backend.busy && !backend.current);
        assert(publishes==old_count && memcmp(target,before,sizeof target)==0);
        assert(fx_reads==(unsigned)(mode>=21)+(unsigned)(mode>=23));
        if (mode==20) first->shader_sha256[0]^=1u;
        if (mode==21) first->mip.mip_digest[0]^=1u;
        if (mode==23) archive[0]^=1u;
    }
    mode=0;
    backend.admit_output=checked_output;
    backend.output_context=&source_scope;
    for (mode=25;mode<=26;++mode) {
        output_checks=0;
        const unsigned prior_reads=fx_reads;
        assert(!cup_opening_submit_cpu(&backend,generation,epoch,&source,&destination,material,1,&numeric));
        assert(output_checks==(mode==25 ? 1u : 2u) && fx_reads==prior_reads+(mode==26));
        assert(publishes==old_count && memcmp(target,before,sizeof target)==0 && !adapter.busy);
    }
    output_checks=0;
    mode=24;
    backend.publish_context=&source_scope;
    assert(cup_opening_submit_cpu(&backend,generation,epoch,&source,&destination,material,1,&numeric));
    const uint8_t expected[]={11,255,255,255,11,255,255,255};
    assert(output_checks==2 && fx_reads==4 && publishes==old_count+1 && memcmp(target,expected,sizeof target)==0);
    assert(!adapter.busy && !adapter.ticket_address && !backend.busy && !backend.current);
    numeric.grain_texture=cup_rt_new(CUP_START_FX_TEXTURE,4u);
    assert(numeric.grain_texture && numeric.grain_texture!=fx_texture);
    output_checks=0;
    assert(!cup_opening_submit_cpu(&backend,generation,epoch,&source,&destination,material,1,&numeric));
    assert(output_checks==1 && fx_reads==4 && publishes==old_count+1 &&
        memcmp(target,expected,sizeof target)==0 && !adapter.busy);
    numeric.grain_texture=fx_texture;
    output_checks=0;
    assert(cup_opening_submit_cpu(&backend,generation,epoch,&source,&destination,material,1,&numeric));
    assert(output_checks==2 && fx_reads==5 && publishes==old_count+2 && memcmp(target,expected,sizeof target)==0);
    fx_texture=next;
    numeric.grain_texture=next;
    output_checks=0;
    assert(cup_opening_submit_cpu(&backend,generation,epoch,&source,&destination,material,1,&numeric));
    const uint8_t green[]={11,0,255,255,11,0,255,255};
    assert(output_checks==2 && fx_reads==6 && publishes==old_count+3 && memcmp(target,green,sizeof target)==0);
    candidates[2]=candidates[0];
    rules.count=3; /* Duplicate identity is ambiguous, even with equal digest. */
    assert(!cup_opening_submit_cpu(&backend,generation,epoch,&source,&destination,material,1,&numeric));
    assert(fx_reads==6 && publishes==old_count+3 && memcmp(target,green,sizeof target)==0);
    numeric.grain_texture=0;

}

int main(void) {
    topology();
    bind_arena();
    backend=(CupOpeningSubmitCpu){.context=&backend,.frame=20,.active=active,.capture=capture,
                                 .builtin=builtin,.material_texture=resolve,.view=view,.publish=publish};
    numeric=(CupOpeningMaterial){.material=material,.generation=generation,.epoch=9,.sealed=1,
                                 .keys={[1]=material},.written=2,.values={[1]={0x3f800000}}};
    assert(!cup_opening_submit_cpu(&backend,generation,8,&source,&destination,material,1,&numeric));
    assert(!captures);
    for (unsigned i=1;i<=8;i++) {
        mode=i;
        if (mode==8) numeric.written=0;
        assert(!cup_opening_submit_cpu(&backend,generation,9,&source,&destination,material,1,&numeric));
        assert(!publishes && !target[0] && !backend.busy);
        backend.frame=20;
        if (generation!=cup_rt_generation()) bind_arena();
        numeric.written=2;
    }
    mode=0;
    assert(cup_opening_submit_cpu(&backend,generation,9,&source,&destination,material,1,&numeric));
    const uint8_t expected[]={11,44,255,255,11,44,255,255};
    assert(captures==9 && views>=2 && publishes==1 && !backend.busy &&
           memcmp(target,expected,sizeof target)==0);
    const uint8_t before[]={77,78,79,80,81,82,83,84};
    memcpy(target,before,sizeof target);
    for (mode=10;mode<=13;++mode) {
        assert(!cup_opening_submit_cpu(&backend,generation,9,&source,&destination,material,1,&numeric));
        assert(publishes==1 && !backend.busy && memcmp(target,before,sizeof target)==0);
    }
    mode=9;
    assert(cup_opening_submit_cpu(&backend,generation,9,&source,&destination,material,1,&numeric));
    const uint8_t merged[]={11,78,255,80,11,82,255,84};
    assert(publishes==2 && !backend.busy && memcmp(target,merged,sizeof target)==0);
    backend.begin_samples=begin_samples;
    assert(!cup_opening_submit_cpu(&backend,generation,9,&source,&destination,material,1,&numeric));
    assert(!begins && !ends && captures==14);
    backend.end_samples=end_samples;
    const unsigned attempts[]={1,4,5,7,14,15,16,17};
    for (unsigned i=0;i<sizeof attempts/sizeof *attempts;++i) {
        mode=attempts[i];
        assert(!cup_opening_submit_cpu(&backend,generation,9,&source,&destination,material,1,&numeric));
        assert(publishes==2 && !backend.busy && !sample_ticket &&
               memcmp(target,merged,sizeof target)==0);
        if (generation!=cup_rt_generation()) bind_arena();
        backend.frame=20;
    }
    assert(begins==7 && ends==6);
    mode=0;
    assert(cup_opening_submit_cpu(&backend,generation,9,&source,&destination,material,1,&numeric));
    assert(begins==8 && ends==7 && publishes==3 && !sample_ticket &&
           memcmp(target,expected,sizeof target)==0);
    backend.sample_context=&material_scope;
    backend.material_view=split_view;
    backend.begin_samples=0;backend.end_samples=0;
    assert(!cup_opening_submit_cpu(&backend,generation,9,&source,&destination,material,1,&numeric));
    assert(begins==8 && ends==7 && !material_views);
    backend.begin_samples=split_begin;backend.end_samples=split_end;
    memcpy(target,before,sizeof target);
    mode=18;
    assert(!cup_opening_submit_cpu(&backend,generation,9,&source,&destination,material,1,&numeric));
    assert(begins==9 && ends==8 && material_views==1 && publishes==3 &&
           !sample_ticket && memcmp(target,before,sizeof target)==0);
    mode=0;
    assert(cup_opening_submit_cpu(&backend,generation,9,&source,&destination,material,1,&numeric));
    assert(begins==10 && ends==9 && material_views==2 && publishes==4 &&
           !sample_ticket && memcmp(target,expected,sizeof target)==0);
    backend.source_context=&source_scope;
    backend.source_view=split_source;
    backend.view=0;
    mode=19;
    assert(!cup_opening_submit_cpu(&backend,generation,9,&source,&destination,material,1,&numeric));
    assert(begins==11 && ends==10 && material_views==2 && publishes==4);
    mode=0;
    assert(cup_opening_submit_cpu(&backend,generation,9,&source,&destination,material,1,&numeric));
    assert(begins==12 && ends==11 && material_views==3 && publishes==5 &&
           !sample_ticket && memcmp(target,expected,sizeof target)==0);
    assert(!backend.current && !cup_opening_submit_cpu_fragment_sha256(&backend,0));
    strict_material_integration();
    return 0;
}
