#include "cuphead_opening_submit_cpu.h"
#include "cuphead_object_arena.h"
#include "cuphead_opening_fragment_constants.h"
#include "cuphead_start_fx_cache.h"

typedef struct {
    CupOpeningSubmitCpu *owner;
    CupOpeningSubmitCpu config;
    CupOpeningCpuTicket ticket;
    const CupOpeningMaterial *numbers;
} Submission;

static int active(const Submission *s) {
    const CupOpeningCpuTicket *t=&s->ticket;
    return s->owner->frame==t->frame && cup_rt_generation()==t->generation &&
           s->config.active(s->config.context,t)==1 &&
           s->owner->frame==t->frame && cup_rt_generation()==t->generation;
}
static uint32_t sample_epoch(void *ctx) {
    const Submission *s=ctx;
    return active(s) ? s->ticket.epoch : 0;
}
static int texture(void *ctx,const unsigned char *material,const char *name,
                   const unsigned char **out) {
    const Submission *s=ctx;
    const unsigned char *texture=0;
    if (!out || material!=s->ticket.material || !s->config.material_texture || !active(s) ||
        s->config.material_texture(s->config.context,&s->ticket,name,&texture)!=1 || !active(s) ||
        (s->numbers->grain_texture && (texture!=s->numbers->grain_texture ||
                                      cup_rt_typeof(texture)!=CUP_START_FX_TEXTURE))) return 0;
    *out=texture;
    return 1;
}
static void *sample_context(const Submission *s) {
    return s->config.sample_context ? s->config.sample_context : s->config.context;
}

static int view(void *ctx,uint32_t pass,const CupOpeningSampleRoute *route,
                const unsigned char *image,CupOpeningSampler *out) {
    const Submission *s=ctx;
    if (pass!=s->ticket.pass || !route || !active(s)) return 0;
    if (route->role==CUP_OPENING_MATERIAL && s->config.material_view)
        return s->config.material_view(sample_context(s),&s->ticket,route,image,out)==1;
    if (route->role==CUP_OPENING_SOURCE && s->config.source_view)
        return s->config.source_view(s->config.source_context ? s->config.source_context : s->config.context,
                                     &s->ticket,route,image,out)==1;
    return s->config.view && s->config.view(s->config.context,&s->ticket,route,image,out)==1;
}

static int vertex_words(Submission *s,const CupOpeningFragmentPass *vertex,uint32_t *packed) {
    const uint32_t pass=s->ticket.pass;
    const CupOpeningNamedPass *p=&cup_original_opening_named[pass];
    if (vertex->constant_count>CUP_OPENING_RASTER_WORDS ||
        (vertex->constant_count && (!vertex->constants || !p->rows ||
         p->count>CUP_OPENING_VERTEX_UNIFORMS))) return 0;
    for (uint32_t i=0;i<vertex->constant_count;++i) {
        const CupOpeningFragmentWord *w=vertex->constants+i;
        const CupOpeningNamedLane *found=0;
        if (w->lane>=4u || !active(s)) return 0;
        for (uint32_t j=0;j<p->count;++j) {
            const CupOpeningNamedRow *row=p->rows+j;
            if (row->buffer!=w->slot || row->vector!=w->vector) continue;
            if (found) return 0;
            found=row->lanes+w->lane;
        }
        if (!found || !found->buffer || !found->variable || (found->byte_offset&3u)) return 0;
        if (cup_opening_material_owns(pass,found->buffer,found->variable)) {
            if (!cup_opening_material_word(s->numbers,pass,found->buffer,found->variable,
                                          found->byte_offset,packed+i)) return 0;
        } else if (!s->config.builtin ||
                   s->config.builtin(s->config.context,&s->ticket,0u,found->buffer,found->variable,
                                     found->byte_offset,packed+i)!=1) return 0;
        if (!active(s)) return 0;
    }
    return 1;
}

static int pixel_builtin(void *ctx,uint32_t pass,const char *buffer,const char *variable,
                         uint32_t offset,uint32_t *out) {
    const Submission *s=ctx;
    return pass==s->ticket.pass && s->config.builtin && active(s) &&
           s->config.builtin(s->config.context,&s->ticket,1u,buffer,variable,offset,out)==1;
}

static int raster(Submission *s,CupOpeningCpuDraw *d,
                  const CupOpeningRasterGeometry *geometry,const uint32_t *ps) {
    const CupOpeningCpuTicket *t=&s->ticket;
    CupOpeningPreparedSamples samples;
    const CupOpeningSampleOwner owner={s,sample_epoch,texture,view};
    const CupOpeningFragmentPass *p=&cup_original_opening_fragments[t->pass];
    if (!active(s) ||
        !cup_opening_prepare_samples(&owner,t->pass,t->epoch,t->source,t->material,&samples))
        return 0;
    const CupOpeningBlitVaryings *v=&geometry->varyings;
    const CupOpeningScreenQuad quad={
        {v->corners[0],v->corners[1],v->corners[2],v->corners[3]},ps,
        v->count,p->constant_count,geometry->diagonal
    };
    int masked=(d->proof&CUP_OPENING_CPU_MASKED_COLOR)!=0;
    return cup_opening_raster_quad_masked(p,&quad,&samples,t->epoch,&d->scratch,
               masked ? d->write_mask : 15u,masked ? &d->prior : 0) && active(s);
}

static int output_current(const Submission *s,const CupOpeningRasterSurface *surface)
{
    if (!active(s)) return 0;
    return !s->config.admit_output ||
        (s->config.admit_output(s->config.output_context,&s->ticket,surface)==1 && active(s));
}

static int draw(Submission *s) {
    const CupOpeningCpuTicket *t=&s->ticket;
    CupOpeningCpuDraw d={0};
    CupOpeningRasterGeometry geometry;
    const CupOpeningFragmentPass *p=&cup_original_opening_fragments[t->pass];
    const CupOpeningFragmentPass *vertex=&cup_original_opening_cpu_vertices[t->pass];
    uint32_t vs[CUP_OPENING_RASTER_WORDS],ps[CUP_OPENING_RASTER_WORDS];
    if (!active(s) || s->config.capture(s->config.context,t,s->numbers,&d)!=1 ||
        !output_current(s,&d.scratch) || (d.proof!=CUP_OPENING_CPU_STATE &&
         d.proof!=(CUP_OPENING_CPU_STATE|CUP_OPENING_CPU_MASKED_COLOR)) ||
        !vertex_words(s,vertex,vs) ||
        !cup_opening_pack_fragment_constants(p,&cup_original_opening_fragment_constants[t->pass],
            s->numbers,t->pass,t->epoch,sample_epoch,pixel_builtin,s,ps,p->constant_count))
        return 0;
    if (((d.proof&CUP_OPENING_CPU_MASKED_COLOR)!=0 && (!d.write_mask || d.write_mask>=15u)) ||
        !cup_opening_eval_blit_ia(t->pass,&d.ia,vs,vertex->constant_count,&geometry) ||
        !active(s)) return 0;
    if (s->config.begin_samples && s->config.begin_samples(sample_context(s),t)!=1) return 0;
    const int ok=raster(s,&d,&geometry,ps);
    const int closed=!s->config.end_samples || s->config.end_samples(sample_context(s),t)==1;
    if (!ok || !closed || !output_current(s,&d.scratch)) return 0;
    void *destination=s->config.publish_context ? s->config.publish_context : s->config.context;
    return s->config.publish(destination,t,&d.scratch)==1;
}

const uint8_t *cup_opening_submit_cpu_fragment_sha256(const CupOpeningSubmitCpu *cfg,
    const CupOpeningCpuTicket *t)
{
    if (!cfg || !t || !cfg->busy || cfg->current!=t || t->pass>=3u ||
        !t->generation || cup_rt_generation()!=t->generation || cfg->frame!=t->frame) return 0;
    const CupOpeningFragmentPass *pass=&cup_original_opening_fragments[t->pass];
    return pass->eval ? pass->source_sha256 : 0;
}

int cup_opening_submit_cpu(void *ctx,uint32_t generation,uint32_t epoch,unsigned char *src,
                           unsigned char *dst,unsigned char *material,uint32_t pass,
                           const CupOpeningMaterial *numeric) {
    CupOpeningSubmitCpu *cfg=ctx;
    if (!cfg || cfg->busy || cfg->current || !cfg->frame || !cfg->active || !cfg->capture ||
        (!cfg->view && (!cfg->source_view || !cfg->material_view)) ||
        !cfg->publish || (cfg->output_context && !cfg->admit_output) || (!cfg->begin_samples)!=(!cfg->end_samples) ||
        ((cfg->sample_context || cfg->material_view) && !cfg->begin_samples) || !generation || !epoch || !src || src==dst || !material || pass>=3 ||
        !numeric || !numeric->sealed || numeric->generation!=generation ||
        numeric->epoch!=epoch || numeric->material!=material)
        return 0;
    Submission s={cfg,*cfg,{generation,epoch,cfg->frame,pass,src,dst,material},numeric};
    cfg->busy=1;
    cfg->current=&s.ticket;
    const int ok=draw(&s);
    cfg->current=0;
    cfg->busy=0;
    return ok;
}
