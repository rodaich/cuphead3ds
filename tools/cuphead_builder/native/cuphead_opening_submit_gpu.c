#include "cuphead_opening_submit_gpu.h"
#include "cuphead_opening_uniform_source.h"
#include "cuphead_object_arena.h"

typedef struct {
    CupOpeningSubmitGpu config;
    const CupOpeningMaterial *material_values;
    CupOpeningNamedSource uniform;
    uint32_t generation,epoch,pass;
    unsigned char *source,*destination,*material;
} Submit;

static int active(void *ctx,uint32_t epoch,uint32_t frame) {
    const Submit *s = ctx;
    return epoch==s->epoch && frame==s->config.frame &&
           cup_rt_generation()==s->generation &&
           s->config.active(s->config.context,s->generation,epoch,frame,
                            s->source,s->destination)==1 &&
           cup_rt_generation()==s->generation;
}
static uint32_t source_epoch(void *ctx) {
    const Submit *s = ctx;
    return active(ctx,s->epoch,s->config.frame) ? s->epoch : 0;
}
static uint32_t uniform_epoch(void *ctx) {
    Submit *s = ctx;
    return cup_opening_named_epoch(&s->uniform);
}
static int word(void *ctx,uint32_t pass,const char *buffer,const char *variable,
                uint32_t off,uint32_t *out) {
    const Submit *s = ctx;
    if (pass!=s->pass) return 0;
    if (cup_opening_material_owns(pass,buffer,variable))
        return cup_opening_material_word(s->material_values,pass,buffer,variable,off,out);
    return s->config.builtin(s->config.context,pass,buffer,variable,off,out)==1;
}
static int uniforms(void *ctx,uint32_t pass,uint32_t buffer,uint32_t vector,uint32_t out[4]) {
    Submit *s=ctx;
    return cup_opening_named_read(&s->uniform,pass,buffer,vector,out);
}
static int geometry(void *ctx,uint32_t pass) {
    const Submit *s=ctx;
    return pass==s->pass && active(ctx,s->epoch,s->config.frame) &&
           s->config.geometry(s->config.context,pass,s->source,s->destination,s->material)==1;
}
int cup_opening_submit_gpu(void *context,uint32_t generation,uint32_t epoch,
    unsigned char *source,unsigned char *destination,unsigned char *material,uint32_t pass,
    const CupOpeningMaterial *numeric) {
    const CupOpeningSubmitGpu *cfg=context;
    if (!cfg || !cfg->active || !cfg->builtin || !cfg->geometry || !cfg->frame ||
        !source || source==destination || !material || !generation || !epoch ||
        pass>=CUP_OPENING_VERTEX_PASSES || !numeric || !numeric->sealed ||
        numeric->generation!=generation || numeric->epoch!=epoch || numeric->material!=material)
        return 0;
    Submit s={.config=*cfg,.material_values=numeric,.generation=generation,.epoch=epoch,
              .pass=pass,.source=source,.destination=destination,.material=material};
    s.uniform=(CupOpeningNamedSource){.ctx=&s,.epoch=source_epoch,.word=word,
                                      .expected_epoch=epoch};
    return cup_opening_vertex_gpu_submit(cfg->gpu,pass,epoch,cfg->frame,uniform_epoch,
        uniforms,active,geometry,cfg->restore,&s);
}
