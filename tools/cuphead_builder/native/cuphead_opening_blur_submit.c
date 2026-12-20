#include "cuphead_opening_blur_submit.h"
#include "cuphead_object_arena.h"

static int active(CupOpeningBlurSubmit *s,const CupOpeningBlurTicket *t)
{
    return t->generation==cup_rt_generation() && s->active(s->context,t)==1 &&
           t->generation==cup_rt_generation();
}
static int same_digest(const uint8_t *a,const uint8_t *b)
{
    uint8_t any=0;
    if (!a || !b) return 0;
    for (unsigned i=0;i<32u;++i) {
        if (a[i]!=b[i]) return 0;
        any|=a[i];
    }
    return any!=0;
}
static int words(CupOpeningBlurSubmit *s,const CupOpeningBlurTicket *t,uint32_t stage,
    const CupOpeningFragmentPass *kernel,const CupOpeningBlurLane *lanes,uint32_t count,
    const uint32_t parameter[4],uint32_t *out)
{
    if (count!=kernel->constant_count || count>CUP_OPENING_RASTER_WORDS ||
        (count && (!lanes || !kernel->constants))) return 0;
    for (uint32_t i=0;i<count;++i) {
        const CupOpeningBlurLane *r=lanes+i;
        const CupOpeningFragmentWord *k=kernel->constants+i;
        if (!r->buffer || !r->variable || (r->byte_offset&3u) || k->slot!=r->location.slot ||
            k->vector!=r->location.vector || k->lane!=r->location.lane) return 0;
        if (r->parameter_lane<4u) out[i]=parameter[r->parameter_lane];
        else if (r->parameter_lane!=CUP_OPENING_BLUR_EXTERNAL || !active(s,t) ||
                 s->builtin(s->context,t,stage,r->buffer,r->variable,r->byte_offset,out+i)!=1 ||
                 !active(s,t)) return 0;
    }
    return 1;
}

static int draw(CupOpeningBlurSubmit *s,const CupOpeningBlurTicket *t)
{
    const CupOpeningBlurDrawBinding *b=cup_original_opening_blur_draw_bindings+t->pass;
    const CupOpeningFragmentPass *v=cup_original_opening_blur_cpu_vertices+t->pass;
    const CupOpeningFragmentPass *p=cup_original_opening_blur_fragments+t->pass;
    if (!same_digest(b->vertex_sha256,v->source_sha256) ||
        !same_digest(b->fragment_sha256,p->source_sha256) ||
        b->source.role!=CUP_OPENING_SOURCE || !b->source.resource || !active(s,t)) return 0;
    void *targets=s->target_context?s->target_context:s->context;
    CupOpeningBlurDraw captured={0};
    CupOpeningCpuDraw *d=&captured.draw;
    if (s->capture(s->context,t,&captured)!=1 || !active(s,t) ||
        (d->proof!=CUP_OPENING_CPU_STATE && d->proof!=(CUP_OPENING_CPU_STATE|CUP_OPENING_CPU_MASKED_COLOR)) ||
        s->admit(targets,t,&d->scratch)!=1 || !active(s,t)) return 0;
    uint32_t vs[CUP_OPENING_RASTER_WORDS],ps[CUP_OPENING_RASTER_WORDS];
    const uint32_t *parameter=s->managed_parameter?s->managed_parameter:captured.parameter;
    CupOpeningRasterGeometry geom;
    if (!words(s,t,0u,v,b->vertex,b->vertex_count,parameter,vs) ||
        !words(s,t,1u,p,b->fragment,b->fragment_count,parameter,ps) ||
        !cup_opening_eval_blit_program(v,p,&d->ia,vs,v->constant_count,&geom) || !active(s,t)) return 0;
    CupOpeningSampler sampler={0};
    if (s->source(s->context,t,&b->source,t->pass?t->temporary:t->camera_source,&sampler)!=1 ||
        !active(s,t) ||
        (s->admit_source && (s->admit_source(targets,t,&sampler)!=1 || !active(s,t)))) return 0;
    if (!t->pass && s->camera_filter &&
        (*s->camera_filter!=1u || sampler.min_filter!=CUP_OPENING_LINEAR ||
         sampler.mag_filter!=CUP_OPENING_LINEAR || sampler.wrap_u!=s->camera_wrap_u ||
         sampler.wrap_v!=s->camera_wrap_v)) return 0;
    CupOpeningPreparedSamples samples={.count=CUP_OPENING_BLUR_TAPS,.epoch=t->epoch};
    for (uint32_t i=0;i<samples.count;++i)
        samples.sites[i]=(CupOpeningSampleSite){sampler,b->source.texture,b->source.sampler};
    const CupOpeningBlitVaryings *q=&geom.varyings;
    const CupOpeningScreenQuad quad={{q->corners[0],q->corners[1],q->corners[2],q->corners[3]},ps,
                                     q->count,p->constant_count,geom.diagonal};
    const int masked=(d->proof&CUP_OPENING_CPU_MASKED_COLOR)!=0;
    if ((masked && ((!t->pass && s->complete_first_pass) || !d->write_mask || d->write_mask>=15u)) ||
        !cup_opening_raster_quad_masked(p,&quad,&samples,t->epoch,&d->scratch,
             masked ? d->write_mask : 15u,masked ? &d->prior : 0) ||
        !active(s,t) || s->admit(targets,t,&d->scratch)!=1 || !active(s,t)) return 0;
    return s->stage(targets,t,&d->scratch)==1 && active(s,t);
}

int cup_opening_blur_submit(CupOpeningBlurSubmit *s,const CupOpeningBlurTicket *ticket)
{
    if (!s || !ticket || s->busy || !s->active || !s->capture || !s->builtin ||
        !s->source || !s->admit || !s->stage) return 0;
    const CupOpeningBlurTicket t=*ticket;
    if (!t.generation || !t.epoch || !t.frame || !t.temporary_lease || t.pass>=4u ||
        !t.camera_source || !t.temporary || !t.material || !t.final_target ||
        t.camera_source==t.temporary || t.camera_source==t.final_target || t.temporary==t.final_target) return 0;
    s->busy=1;
    const int ok=draw(s,&t);
    s->busy=0;
    return ok;
}
