#include "cuphead_boot_start_flow.h"
#include "cuphead_object_arena.h"

static int live(const CupBootStartFlow *s)
{
    return s && s->owner==s && !s->failed && s->generation && s->generation==cup_rt_generation();
}

int cup_boot_start_flow_delta_time(void *ctx,uint32_t *out)
{
    CupBootStartFlow *s=ctx;
    if (!live(s) || !s->busy || !s->frame || !out || s->reading_delta ||
        !s->services.clock.delta_time) return 0;
    if (s->delta_frame==s->frame) {
        *out=s->delta_bits;
        return 1;
    }
    const uint32_t frame=s->frame;
    uint32_t delta=UINT32_MAX;
    s->reading_delta=1;
    const int sampled=s->services.clock.delta_time(s->services.clock.context,&delta);
    s->reading_delta=0;
    if (sampled!=1 || !live(s) || !s->busy || s->frame!=frame ||
        (delta&UINT32_C(0x7f800000))==UINT32_C(0x7f800000) || delta>UINT32_C(0x80000000))
        return 0;
    s->delta_bits=delta;
    s->delta_frame=frame;
    *out=delta;
    return 1;
}

static int retained(void *ctx,const unsigned char *key,unsigned char **out)
{
    CupBootStartFlow *s=ctx;
    return live(s) && s->busy && cup_start_fx_load_retained(s->services.textures,key,out);
}
static int cached(void *ctx,const unsigned char *key,unsigned char **out)
{
    CupBootStartFlow *s=ctx;
    return live(s) && s->busy && cup_start_fx_get_cached(s->services.textures,key,out);
}
static int find_fx(void *ctx,unsigned char **out)
{
    CupBootStartFlow *s=ctx;
    return live(s) && s->busy && s->original.find_fx(0,out)==1 && live(s);
}
static int initialize(void *ctx,unsigned char *effect,unsigned char *textures)
{
    CupBootStartFlow *s=ctx;
    return live(s) && s->busy && s->original.initialize_fx(&s->effect,effect,textures)==1 && live(s);
}
static int supports(void *ctx,uint32_t *out)
{
    CupBootStartFlow *s=ctx;
    return live(s) && s->busy &&
        s->services.renderer.supports_image_effects(s->services.renderer.context,out)==1 && live(s);
}
static int material_truth(void *ctx,const unsigned char *material,uint32_t *out)
{
    CupBootStartFlow *s=ctx;
    return live(s) && s->busy &&
        s->services.renderer.material_truth(s->services.renderer.context,material,out)==1 && live(s);
}
static int material_destroy(void *ctx,unsigned char *material)
{
    CupBootStartFlow *s=ctx;
    return live(s) && s->busy &&
        s->services.renderer.destroy_material_immediately(s->services.renderer.context,material)==1 && live(s);
}
static int animate(void *ctx,unsigned char *effect,unsigned char *iterator)
{
    CupBootStartFlow *s=ctx;
    return live(s) && s->busy &&
        cup_start_fx_animation_task_start(&s->grain,effect,iterator) && live(s);
}
static int dispatch_fonts(void *ctx,unsigned char **out)
{
    CupBootStartFlow *s=ctx;
    return live(s) && s->busy && s->original.dispatch_fonts(&s->services.fonts,out)==1 && live(s);
}
static int await(void *ctx,uint32_t frame,const unsigned char *object,uint32_t *ready)
{
    CupBootStartFlow *s=ctx;
    if (!live(s) || !s->busy || frame!=s->frame || !object || !ready) return 0;
    if (object==s->title_task.handle)
        return cup_start_title_coroutine_poll(&s->title_task,frame,object,ready) && live(s);
    if (cup_rt_typeof(object)==CUP_START_WAIT_FOR_SECONDS) {
        uint32_t delta=UINT32_MAX;
        if (s->scaled_wait.object!=object || frame-1u!=s->scaled_wait.last_frame ||
            !cup_boot_start_flow_delta_time(s,&delta)) return 0;
        return cup_start_wait_clock_advance(&s->scaled_wait,frame,object,delta,ready);
    }
    return s->services.await_engine(s->services.await_context,frame,object,ready)==1 && live(s);
}

int cup_boot_start_flow_bind(CupBootStartFlow *s,uint32_t g,const CupBootStartMethods *m,const CupBootStartServices *v)
{
    if (!s || s->owner || s->generation || s->parent.generation || s->grain.owner ||
        s->title_task.parent || !g || g!=cup_rt_generation() || !m || !v ||
        !m->start || !m->fx_parent || !m->find_fx || !m->initialize_fx ||
        !m->title_parent || !m->title_child || !m->animate_child || !m->fonts_parent ||
        !m->dispatch_fonts || !v->textures || !v->textures->plan || v->textures->generation!=g ||
        !v->clock.delta_time || !v->renderer.supports_image_effects ||
        !v->renderer.material_truth || !v->renderer.destroy_material_immediately || v->renderer.start_animation ||
        !v->settings.settings || !v->fonts.legacy || !v->fonts.tmp ||
        !v->later.move || !v->await_engine) return 0;
    const CupStartFxAnimation shared_clock={s,cup_boot_start_flow_delta_time};
    if (!cup_start_fx_animation_task_bind(&s->grain,g,&shared_clock,m->animate_child) ||
        !cup_start_title_coroutine_bind(&s->title_task,&s->parent,m->title_child)) return 0;
    s->original=*m;
    /* Bind the engine services individually; the freestanding ARM11
     * flow is also linked into verification units without a libc memcpy. */
    s->services.textures=v->textures;
    s->services.clock=v->clock;
    s->services.renderer=v->renderer;
    s->services.settings=v->settings;
    s->services.fonts=v->fonts;
    s->services.later=v->later;
    s->services.await_engine=v->await_engine;
    s->services.await_context=v->await_context;
    s->entry=(CupFirstStartContinuation){m->fx_parent,&s->fx};
    s->fx=(CupFirstStartFx){s,retained,find_fx,cached,initialize,{m->title_parent,&s->title}};
    s->effect=(CupStartFxInitialize){s,supports,material_truth,material_destroy,animate};
    s->title=(CupStartTitleParent){&s->title_task,v->settings,cup_start_title_coroutine_start,
                                 {m->fonts_parent,&s->fonts}};
    s->fonts=(CupStartFonts){s,dispatch_fonts,v->later};
    s->generation=g;
    s->owner=s;
    return 1;
}

int cup_boot_start_flow_begin_frame(CupBootStartFlow *s,uint32_t frame)
{
    if (!live(s) || s->busy || !frame || frame<=s->frame ||
        (s->started && s->parent_frame!=s->frame) || !cup_start_fx_animation_task_frame(&s->grain,frame))
        return 0;
    s->frame=frame;
    return 1;
}

static CupFirstStartStep publish_step(CupBootStartFlow *s,CupFirstStartStep step)
{
    s->busy=0;
    s->parent_frame=s->frame;
    if (!live(s) || (step!=CUP_FIRST_START_WAIT && step!=CUP_FIRST_START_HANDOFF &&
                     step!=CUP_FIRST_START_DONE)) {
        s->failed=1;
        return CUP_FIRST_START_FAIL;
    }
    if (step==CUP_FIRST_START_HANDOFF) {
        unsigned char *current=0;
        if (!cup_first_start_yielded(&s->parent,&current) ||
            (s->scaled_wait.object ? s->scaled_wait.object!=current :
                (cup_rt_typeof(current)==CUP_START_WAIT_FOR_SECONDS &&
                 !cup_start_wait_clock_begin(&s->scaled_wait,s->frame,current)))) {
            s->failed=1;
            return CUP_FIRST_START_FAIL;
        }
    }
    return step;
}

CupFirstStartStep cup_boot_start_flow_start(CupBootStartFlow *s,unsigned char *receiver)
{
    if (!live(s) || s->busy || s->started || !s->frame ||
        cup_rt_typeof(receiver)!=CUP_FIRST_START_RECEIVER) return CUP_FIRST_START_REJECT;
    s->started=1;
    s->busy=1;
    return publish_step(s,s->original.start(&s->parent,s->frame,receiver,&s->entry));
}

CupFirstStartStep cup_boot_start_flow_resume(CupBootStartFlow *s)
{
    if (!live(s) || s->busy || !s->started || !s->frame || s->frame==s->parent_frame)
        return CUP_FIRST_START_REJECT;
    s->busy=1;
    CupFirstStartStep step=cup_first_start_tick(&s->parent,s->frame);
    if (step==CUP_FIRST_START_HANDOFF)
        step=cup_first_start_poll_handoff(&s->parent,s->frame,await,s);
    return publish_step(s,step);
}

int cup_boot_start_flow_tick_effect(CupBootStartFlow *s)
{
    if (!live(s) || s->busy || !s->started || !s->frame) return 0;
    s->busy=1;
    const int accepted=cup_start_fx_animation_task_tick(&s->grain);
    s->busy=0;
    if (!accepted || !live(s)) {
        s->failed=1;
        return 0;
    }
    return 1;
}
