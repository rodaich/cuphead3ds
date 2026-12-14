#include "cuphead_opening_submit_cpu.h"
#include "cuphead_object_arena.h"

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
    return material==s->ticket.material && s->config.material_texture && active(s) &&
           s->config.material_texture(s->config.context,&s->ticket,name,out)==1;
}
static int view(void *ctx,uint32_t pass,const CupOpeningSampleRoute *route,
                const unsigned char *image,CupOpeningSampler *out) {
    const Submission *s=ctx;
    return pass==s->ticket.pass && active(s) &&
           s->config.view(s->config.context,&s->ticket,route,image,out)==1;
}

static int draw(Submission *s) {
    const CupOpeningCpuTicket *t=&s->ticket;
    CupOpeningCpuDraw d={0};
    CupOpeningBlitVaryings v;
    CupOpeningPreparedSamples samples;
    const CupOpeningSampleOwner owner={s,sample_epoch,texture,view};
    const CupOpeningFragmentPass *p=&cup_original_opening_fragments[t->pass];
    if (!active(s) || s->config.capture(s->config.context,t,s->numbers,&d)!=1 ||
        !active(s) || d.proof!=CUP_OPENING_CPU_STATE || d.diagonal>1 ||
        d.fragment_count!=p->constant_count ||
        !cup_opening_eval_blit_vertices(t->pass,&d.vertices,&v) ||
        !cup_opening_prepare_samples(&owner,t->pass,t->epoch,t->source,t->material,&samples))
        return 0;
    const CupOpeningScreenQuad quad={
        {v.corners[0],v.corners[1],v.corners[2],v.corners[3]},d.fragment_constants,
        v.count,d.fragment_count,d.diagonal
    };
    if (!cup_opening_raster_quad(p,&quad,&samples,t->epoch,&d.scratch) || !active(s))
        return 0;
    return s->config.publish(s->config.context,t,&d.scratch)==1;
}

int cup_opening_submit_cpu(void *ctx,uint32_t generation,uint32_t epoch,unsigned char *src,
                           unsigned char *dst,unsigned char *material,uint32_t pass,
                           const CupOpeningMaterial *numeric) {
    CupOpeningSubmitCpu *cfg=ctx;
    if (!cfg || cfg->busy || !cfg->frame || !cfg->active || !cfg->capture || !cfg->view ||
        !cfg->publish || !generation || !epoch || !src || src==dst || !material || pass>=3 ||
        !numeric || !numeric->sealed || numeric->generation!=generation ||
        numeric->epoch!=epoch || numeric->material!=material)
        return 0;
    Submission s={cfg,*cfg,{generation,epoch,cfg->frame,pass,src,dst,material},numeric};
    cfg->busy=1;
    const int ok=draw(&s);
    cfg->busy=0;
    return ok;
}
