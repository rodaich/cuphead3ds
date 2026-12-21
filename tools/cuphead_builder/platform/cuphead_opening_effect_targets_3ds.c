#include "cuphead_opening_effect_targets_3ds.h"
#include "cuphead_object_arena.h"
#include "cuphead_boot_settings.h"
#include "cuphead_managed_string.h"
#include "cuphead_unity_objects.h"

static int same_target(CupOpeningChainTarget a,CupOpeningChainTarget b)
{
    return a.texture==b.texture && a.backing==b.backing;
}
static int same_view(const CupOpeningRasterSurface *a,const CupOpeningRasterSurface *b)
{
    return a->rgba==b->rgba && a->bytes==b->bytes && a->width==b->width &&
        a->height==b->height && a->stride==b->stride;
}
static int rows(const CupOpeningRasterSurface *a)
{
    return a && a->rgba && a->bytes==CUP_OPENING_SCANOUT_RGBA_BYTES &&
        a->width==CUP_OPENING_SCANOUT_W && a->height==CUP_OPENING_SCANOUT_H &&
        a->stride==CUP_OPENING_SCANOUT_W*4u;
}
static int apart(const CupOpeningRasterSurface *a,const void *b,size_t n)
{
    const uintptr_t x=(uintptr_t)a->rgba,y=(uintptr_t)b;
    return b && n && a->bytes<=UINTPTR_MAX-x && n<=UINTPTR_MAX-y &&
        (x+a->bytes<=y || y+n<=x);
}
static int texture(unsigned char *r)
{
    return r && cup_rt_typeof(r)==CUP_OPENING_CHAIN_TEXTURE &&
        cup_u_is_known_object(r,CUP_OPENING_CHAIN_TEXTURE) && !cup_u_equal(r,0);
}
static int frame(CupOpeningEffectTargets3ds *s,const CupOpeningSceneTargets *t,
                 CupOpeningRasterSurface *d)
{
    return s && s->owner==s && t && t==&s->pass->scanout->scene->targets && s->pass->owner==s->pass &&
        s->registry->owner==s->registry && s->registry->offscreen==s->pass->offscreen &&
        s->registry->scanout==s->pass->scanout && (s->grain ? s->pass->cpu->output_context==s->grain :
         s->pass->cpu->output_context==s->registry && !s->pass->cpu->busy && !s->pass->cpu->current) &&
        cup_opening_camera_pass_3ds_current(s->pass,t) &&
        cup_opening_targets_3ds_plain_destination(s->registry,t,d) &&
        rows(d) && rows(&s->pass->source) && apart(d,s->pass->source.rgba,s->pass->source.bytes);
}
static int scratch(CupOpeningEffectTargets3ds *s,const CupOpeningSceneTargets *t,
                   const CupOpeningRasterSurface *d)
{
    const CupOpeningTargets3ds *r=s->registry;
    const CupOpeningRasterSurface *i=&s->intermediate;
    return texture(s->intermediate_texture) && s->intermediate_texture!=t->source &&
        s->intermediate_texture!=t->destination &&
        apart(i,s->pass->source.rgba,s->pass->source.bytes) && apart(i,d->rgba,d->bytes) &&
        apart(i,r->pair.source_view,CUP_OPENING_RT_BYTES) &&
        apart(i,r->depth,CUP_OPENING_RT_BYTES) && apart(i,r->linear,CUP_OPENING_RT_BYTES) &&
        apart(i,r->scanout->bgr,CUP_OPENING_SCANOUT_BYTES) &&
        apart(i,r->fx_encoded,r->fx_encoded_bytes) && apart(i,r->fx_rgba,r->fx_rgba_bytes);
}
static int ticket(CupOpeningEffectTargets3ds *s,const CupOpeningSceneTargets *t)
{
    return t && s->ticket.frame && t->frame==s->ticket.frame && t->generation==s->ticket.generation &&
        t->epoch==s->ticket.epoch && t->effect==s->ticket.effect &&
        t->source==s->ticket.source && t->destination==s->ticket.destination;
}
static int active(CupOpeningEffectTargets3ds *s,const CupOpeningSceneTargets *t,
                  const CupOpeningChainPlan *p,int intermediate_live)
{
    CupOpeningRasterSurface d={0};
    if (!s || s->owner!=s || !p || !ticket(s,t) || s->failed ||
        !frame(s,t,&d) || !same_view(&d,&s->destination) ||
        !same_view(&s->pass->source,&s->source)) return 0;
    const CupOpeningChainPlan *a=&s->issued;
    const CupOpeningSceneTargets *staged=&s->pass->scanout->staged;
    if (staged->frame && (intermediate_live || s->consumed!=(a->count?a->count:1) || !ticket(s,staged)))
        return 0;
    return a->frame==p->frame && a->generation==p->generation && a->epoch==p->epoch &&
        a->revision==p->revision && a->revision==s->registry->scene_revision &&
        a->count==p->count && a->order[0]==p->order[0] && a->order[1]==p->order[1] &&
        same_target(a->source,p->source) && same_target(a->destination,p->destination) &&
        same_target(a->intermediate,p->intermediate) && a->intermediate_lease==p->intermediate_lease &&
        (intermediate_live ? s->leased && scratch(s,t,&d) : !s->leased);
}
static int is_active(void *v,const CupOpeningSceneTargets *t,const CupOpeningChainPlan *p,int live)
{
    CupOpeningEffectTargets3ds *s=v;
    return s && !s->busy && active(s,t,p,live);
}
static uint8_t wrap(uint8_t value)
{
    static const uint8_t native[]={CUP_OPENING_WRAP,CUP_OPENING_CLAMP,
        CUP_OPENING_MIRROR,CUP_OPENING_MIRROR_ONCE};
    return value<sizeof native?native[value]:0;
}

static void *target_context(const CupOpeningEffectRenderer3ds *r)
{
    return r->target_context ? r->target_context : r->context;
}

static int describe_target(CupOpeningEffectTargets3ds *s,const CupOpeningSceneTargets *t,
    CupOpeningChainTarget target,const CupOpeningRasterSurface *surface,uint32_t revision,CupOpeningRtState3ds *out)
{
    CupOpeningRtState3ds p={0};
    return s->renderer.describe_target(target_context(&s->renderer),t,&target,&p)==1 &&
        p.proof==CUP_OPENING_RT_PROOF && /* one mip, one sample, exact checked backing */
        same_target(target,p.target) && p.generation==t->generation && p.epoch==t->epoch &&
        p.frame==t->frame && p.revision==revision && p.format==0u && /* original ARGB32 */
        p.width==surface->width && p.height==surface->height && p.filter<=1u &&
        wrap(p.wrap_u) && wrap(p.wrap_v) && ((*out=p),1);
}

static CupOpeningRtState3ds *source_state(CupOpeningEffectTargets3ds *s,const CupOpeningChainStep *x)
{
    CupOpeningRtState3ds *r=x->index?&s->intermediate_state:&s->source_state;
    return (!x->index || s->leased) && same_target(r->target,x->source) &&
        r->generation==x->scene->generation && r->epoch==x->scene->epoch &&
        r->frame==x->scene->frame && r->revision==x->plan->revision ? r : 0;
}
static int plan(void *v,const CupOpeningSceneTargets *t,CupOpeningChainPlan *out)
{
    CupOpeningEffectTargets3ds *s=v;
    CupOpeningRasterSurface d={0},after={0};
    if (!s || s->busy || s->leased || !out || !t || t->frame<=s->ticket.frame ||
        !frame(s,t,&d) || s->pass->cpu->busy || s->pass->cpu->current || s->pass->scanout->staged.frame) return 0;
    const uint32_t rev=s->registry->scene_revision;
    const CupOpeningSceneTargets before=*t;
    const CupOpeningRasterSurface src=s->pass->source;
    uint8_t count=0,order[2]={0};
    s->busy=1;
    const int observed=s->renderer.observe(s->renderer.context,t,&count,order);
    CupOpeningRtState3ds a={0},b={0};
    const int authorized=observed==1 && count<=2 &&
        (!count || describe_target(s,t,(CupOpeningChainTarget){before.source,src.rgba},&src,rev,&a)) &&
        (count!=2 || (scratch(s,t,&d) && describe_target(s,t,
            (CupOpeningChainTarget){s->intermediate_texture,s->intermediate.rgba},&s->intermediate,rev,&b)));
    s->busy=0;
    if (!authorized || observed!=1 || count>2 || s->pass->cpu->busy || s->pass->cpu->current || s->pass->scanout->staged.frame || !frame(s,t,&after) || !rev || rev!=s->registry->scene_revision ||
        t->frame!=before.frame || t->generation!=before.generation || t->epoch!=before.epoch ||
        t->effect!=before.effect || t->source!=before.source || t->destination!=before.destination ||
        !same_view(&src,&s->pass->source) || !same_view(&d,&after) ||
        (count==2 && !scratch(s,t,&d))) return 0;
    s->ticket=before;
    s->source=src;
    s->source_state=a;
    s->intermediate_state=b;
    s->destination=d;
    s->issued=(CupOpeningChainPlan){.generation=t->generation,.epoch=t->epoch,.frame=t->frame,.revision=rev,
        .count=count,.order={order[0],order[1]},.source={t->source,src.rgba},
        .destination={t->destination,d.rgba}};
    s->leased=count==2;
    if (s->leased) {
        s->issued.intermediate=(CupOpeningChainTarget){s->intermediate_texture,s->intermediate.rgba};
        s->issued.intermediate_lease=t->frame;
    }
    s->failed=s->consumed=0;
    *out=s->issued;
    return 1;
}
typedef struct CupOpeningGrainScope3ds {
    CupOpeningEffectTargets3ds *owner;
    const CupOpeningChainStep *step;
    CupOpeningRasterSurface source,destination;
    CupOpeningMip mip;
    uint8_t written;
} GrainScope;

static int grain_live(void *v,uint32_t generation,uint32_t epoch)
{
    const GrainScope *g=v;
    CupOpeningEffectTargets3ds *s=g->owner;
    const CupOpeningChainStep *x=g->step;
    return s->busy && s->grain==g && generation==x->scene->generation && epoch==x->scene->epoch &&
        !s->pass->scanout->staged.frame && active(s,x->scene,x->plan,x->plan->count==2);
}
static int grain_ticket(GrainScope *g,const CupOpeningCpuTicket *t)
{
    const CupOpeningChainStep *x=g->step;
    const CupOpeningSubmitCpu *cpu=g->owner->pass->cpu;
    return t && cpu->busy && cpu->current==t && cpu->frame==t->frame && t->frame==x->scene->frame &&
        t->pass<3 && t->material && t->source==x->source.texture && t->destination==x->destination.texture &&
        grain_live(g,t->generation,t->epoch);
}
int cup_opening_effect_targets_3ds_grain_views(CupOpeningEffectTargets3ds *s,const CupOpeningCpuTicket *t,
    CupOpeningRasterSurface *src,CupOpeningRasterSurface *dst)
{
    if (!s || s->owner!=s || !s->grain || !src || !dst || src==dst || !grain_ticket(s->grain,t)) return 0;
    *src=s->grain->source;
    *dst=s->grain->destination;
    return 1;
}
static int grain_sample(void *v,const CupOpeningCpuTicket *t,const CupOpeningSampleRoute *route,
                       const unsigned char *texture,CupOpeningSampler *out)
{
    GrainScope *g=v;
    CupOpeningSampler result={0};
    if (!out || !grain_ticket(g,t) ||
        !cup_opening_camera_pass_3ds_describe_rows(g->owner->pass,t,route,texture,&g->mip,&result) ||
        !grain_ticket(g,t)) return 0;
    const CupOpeningRtState3ds *p=source_state(g->owner,g->step);
    if (!p) return 0;
    const uint8_t expected=p->filter?CUP_OPENING_LINEAR:CUP_OPENING_POINT;
    if (result.wrap_u!=wrap(p->wrap_u) || result.wrap_v!=wrap(p->wrap_v) ||
        result.min_filter!=expected || result.mag_filter!=expected) return 0;
    *out=result;
    return 1;
}
static int grain_admit(void *v,const CupOpeningCpuTicket *t,const CupOpeningRasterSurface *r)
{
    GrainScope *g=v;
    return r && !g->written && grain_ticket(g,t) && same_view(r,&g->destination);
}
static int grain_publish(void *v,const CupOpeningCpuTicket *t,const CupOpeningRasterSurface *r)
{
    GrainScope *g=v;
    if (!grain_admit(g,t,r)) return 0;
    g->written=1; /* Chain owns the output. Outer camera finish alone can present. */
    return 1;
}
static int grain_submit(void *v,uint32_t generation,uint32_t epoch,unsigned char *src,
    unsigned char *dst,unsigned char *material,uint32_t pass,const CupOpeningMaterial *data)
{
    GrainScope *g=v;
    const CupOpeningChainStep *x=g->step;
    return grain_live(g,generation,epoch) && src==x->source.texture && dst==x->destination.texture &&
        cup_opening_submit_cpu(g->owner->pass->cpu,generation,epoch,src,dst,material,pass,data) &&
        g->written && grain_live(g,generation,epoch);
}
static int grain_plain(void *v,uint32_t generation,uint32_t epoch,unsigned char *src,unsigned char *dst)
{
    GrainScope *g=v;
    CupOpeningEffectRenderer3ds *r=&g->owner->renderer;
    uint32_t proof=0;
    if (g->written || src!=g->step->source.texture || dst!=g->step->destination.texture ||
        !grain_live(g,generation,epoch) || r->grain_plain(r->context,g->step,&proof)!=1 ||
        !grain_live(g,generation,epoch) || !cup_opening_copy_identity_rgba(&g->source,&g->destination,proof))
        return 0;
    g->written=1;
    return 1;
}
static int grain_extent(void *v,uint32_t generation,uint32_t epoch,const unsigned char *tex,
                        uint32_t *w,uint32_t *h)
{
    const GrainScope *g=v;
    if (!w || !h || w==h || tex!=g->step->source.texture || !grain_live(v,generation,epoch)) return 0;
    *w=g->source.width;
    *h=g->source.height;
    return 1;
}
static int grain_settings(void *v,uint32_t generation,uint32_t epoch,unsigned char **out)
{
    const GrainScope *g=v;
    const CupOpeningSceneFrame *s=g->owner->pass->scanout->scene;
    unsigned char *data=0;
    if (!out || !grain_live(v,generation,epoch) || s->flow->owner!=s->flow || s->flow->busy ||
        s->flow->failed || s->flow->generation!=generation || s->flow->frame!=g->step->scene->frame ||
        s->flow->parent_frame!=g->step->scene->frame) return 0;
    const CupStartTitleSource *p=&s->flow->services.settings;
    if (!p->settings || p->settings(p->context,&data)!=1 || !grain_live(v,generation,epoch) ||
        s->flow->owner!=s->flow || s->flow->busy || s->flow->failed || s->flow->generation!=generation ||
        s->flow->frame!=g->step->scene->frame || s->flow->parent_frame!=g->step->scene->frame ||
        !cup_rt_matches_payload(data,CUP_BOOT_SETTINGS_TYPE,56u)) return 0;
    *out=data;
    return 1;
}
static int draw_grain(CupOpeningEffectTargets3ds *s,const CupOpeningChainStep *x,
                      const CupOpeningRasterSurface *src,const CupOpeningRasterSurface *dst)
{
    /* Retain the mounted CPU object identity (the original mip owner pins
       it). Scope only the I/O hooks and always restore them after return. */
    const CupOpeningSceneFrame *scene=s->pass->scanout->scene;
    CupOpeningSubmitCpu *cpu=s->pass->cpu;
    if (s->grain || !scene->flow || !scene->services || !scene->services->use_boot_settings ||
        scene->services->cpu!=cpu || cpu->frame!=x->scene->frame || cpu->busy || cpu->current) return 0;
    const CupOpeningSubmitCpu prior=*cpu;
    CupOpeningRenderDraw draw={.resources=scene->draw.resources};
    GrainScope scope={.owner=s,.step=x,.source=*src,.destination=*dst,
        .mip={src->rgba,src->bytes,src->stride,src->width,src->height}};
    cpu->source_context=cpu->publish_context=cpu->output_context=&scope;
    cpu->source_view=grain_sample;
    cpu->publish=grain_publish;
    cpu->admit_output=grain_admit;
    s->grain=&scope;
    const int ok=cup_opening_render_draw_with_scene_services(&draw,scene->services->unity,&scope,
        grain_live,grain_submit,grain_plain,grain_extent,grain_settings,x->scene->epoch,
        x->component,x->source.texture,x->destination.texture) && scope.written &&
        !cpu->busy && !cpu->current && grain_live(&scope,x->scene->generation,x->scene->epoch);
    s->grain=0;
    *cpu=prior;
    return ok;
}

typedef struct {
    CupOpeningEffectTargets3ds *owner;
    const CupOpeningChainStep *step;
    const CupOpeningRasterSurface *source;
    CupOpeningBlurState state;
    uint8_t setting_filter;
} BlurScope;
static int blur_current(void *v)
{
    const BlurScope *b=v;
    CupOpeningEffectTargets3ds *s=b->owner;
    return s->busy && !s->pass->scanout->staged.frame &&
        active(s,b->step->scene,b->step->plan,b->step->plan->count==2);
}
static int blur_flow(BlurScope *b,const CupBootStartFlow *flow)
{
    return flow && flow->owner==flow && !flow->busy && !flow->failed &&
        flow->generation==b->step->scene->generation && flow->frame==b->step->scene->frame &&
        flow->parent_frame==b->step->scene->frame && blur_current(b);
}
static int blur_original_settings(void *v,unsigned char **out)
{
    BlurScope *b=v;
    const CupBootStartFlow *flow=b->owner->pass->scanout->scene->flow;
    if (!blur_flow(b,flow)) return 0;
    const CupStartTitleSource *p=&flow->services.settings;
    return p->settings && p->settings(p->context,out)==1 && blur_flow(b,flow);
}
static int blur_player_flag(void *v,uint32_t *out)
{
    BlurScope *b=v;
    const CupOpeningEffectRenderer3ds *r=&b->owner->renderer;
    return r->player_in_game(r->context,out);
}
static int blur_player_data(void *v,unsigned char **out)
{
    BlurScope *b=v;
    const CupOpeningEffectRenderer3ds *r=&b->owner->renderer;
    return r->player_data(r->context,out);
}
static int blur_check(void *v,unsigned char *effect,uint32_t *out)
{
    BlurScope *b=v;
    return effect==b->step->component && blur_current(b) &&
        cup_opening_blur_material_owner_check(b->owner->renderer.blur_material,effect,out);
}
static int blur_extent(BlurScope *b,unsigned char *source,uint32_t *out,int height)
{
    if (!out || source!=b->step->source.texture || !blur_current(b)) return 0;
    *out=height?b->source->height:b->source->width;
    return 1;
}
static int blur_width(void *v,unsigned char *source,uint32_t *out){return blur_extent(v,source,out,0);}
static int blur_height(void *v,unsigned char *source,uint32_t *out){return blur_extent(v,source,out,1);}
static int blur_format(void *v,unsigned char *source,uint32_t *out)
{
    BlurScope *b=v;
    CupOpeningRtState3ds *state=source_state(b->owner,b->step);
    if (!out || !state || source!=state->target.texture || !blur_current(b)) return 0;
    *out=state->format;
    return 1;
}
static int blur_set_filter(void *v,unsigned char *source,uint32_t filter)
{
    BlurScope *b=v;
    CupOpeningEffectTargets3ds *s=b->owner;
    const CupOpeningSceneTargets *ticket=b->step->scene;
    CupOpeningRtState3ds *state=source_state(s,b->step);
    if (filter!=1u || !state || source!=state->target.texture || b->setting_filter || !blur_current(b))
        return 0;
    const CupOpeningRtState3ds prior=*state;
    CupOpeningRtState3ds before={0},after={0};
    b->setting_filter=1;
    /* Re-read the managed wrapper instead of updating the renderer's
       snapshot as though the original texture setter already ran. */
    const int ok=describe_target(s,ticket,prior.target,b->source,prior.revision,&before) &&
        before.filter==prior.filter && before.wrap_u==prior.wrap_u && before.wrap_v==prior.wrap_v &&
        blur_current(b) &&
        s->renderer.set_target_filter(target_context(&s->renderer),ticket,&before,filter)==1 &&
        blur_current(b) &&
        describe_target(s,ticket,prior.target,b->source,prior.revision,&after) &&
        after.filter==filter && after.wrap_u==prior.wrap_u && after.wrap_v==prior.wrap_v &&
        blur_current(b);
    b->setting_filter=0;
    if (!ok) return 0;
    *state=after;
    return 1;
}
static int blur_settings(void *v,unsigned char **out)
{
    BlurScope *b=v;
    return cup_opening_blur_state_settings(&b->state,out);
}
static int blur_filter(void *v,unsigned char *data,uint32_t *out)
{
    BlurScope *b=v;
    return cup_opening_blur_state_filter(&b->state,data,out);
}
static int blur_brightness(void *v,unsigned char *data,uint32_t *out)
{
    BlurScope *b=v;
    return cup_opening_blur_state_brightness(&b->state,data,out);
}
static int blur_pow(void *v,uint32_t base,uint32_t exp,uint32_t *out)
{
    BlurScope *b=v;
    return cup_opening_blur_state_pow(&b->state,base,exp,out);
}
static int blur_vector(void *v,unsigned char *material,const unsigned char *key,const uint32_t vector[4])
{
    BlurScope *b=v;
    const CupOpeningBlurRenderBinding *proof=&cup_original_opening_blur_render_binding;
    /* Native CPU renderer reads the original SetVector words from the
       managed call boundary, never from the capture callback. */
    return vector && blur_current(b) && key && proof->property && proof->length &&
        key==cup_rt_intern_string(proof->property,proof->length) &&
        cup_opening_blur_material_owner_matches(b->owner->renderer.blur_material,b->step->component,material);
}
static int draw_blur(CupOpeningEffectTargets3ds *s,const CupOpeningChainStep *x,
                     const CupOpeningRasterSurface *src,const CupOpeningRasterSurface *dst)
{
    CupOpeningBlurRender *r=0;
    CupOpeningBlurSubmit *b=0;
    BlurScope scope={.owner=s,.step=x,.source=src};
    if (s->renderer.blur(s->renderer.context,x,src,dst,&r,&b)!=1 || !blur_current(&scope) ||
        !r || r->busy || !b || b->busy || !s->renderer.blur_material) return 0;
    CupOpeningRtState3ds *rt=source_state(s,x);
    if (!rt) return 0;
    const CupOpeningBlurSubmit prior_submit=*b;
    const CupOpeningBlurStateOps state={&scope,blur_original_settings,blur_player_flag,blur_player_data,blur_current};
    if (!cup_opening_blur_state_bind(&scope.state,&state)) return 0;
    const CupOpeningBlurRender prior=*r;
    r->state_context=&scope;
    r->resources=blur_check;
    r->width=blur_width;
    r->height=blur_height;
    r->format=blur_format;
    r->set_filter=blur_set_filter;
    b->camera_filter=&rt->filter;
    b->camera_wrap_u=wrap(rt->wrap_u);
    b->camera_wrap_v=wrap(rt->wrap_v);
    r->settings=blur_settings;
    r->filter=blur_filter;
    r->brightness=blur_brightness;
    r->pow=blur_pow;
    r->vector=blur_vector;
    const CupOpeningTargets3ds *reg=s->registry;
    const CupOpeningBlurProtected protected[]={
        {s->source.rgba,s->source.bytes},{s->destination.rgba,s->destination.bytes},
        {s->intermediate.rgba,s->intermediate.bytes},{reg->pair.source_view,CUP_OPENING_RT_BYTES},
        {reg->depth,CUP_OPENING_RT_BYTES},{reg->linear,CUP_OPENING_RT_BYTES},
        {reg->scanout->bgr,CUP_OPENING_SCANOUT_BYTES},{reg->fx_encoded,reg->fx_encoded_bytes},
        {reg->fx_rgba,reg->fx_rgba_bytes}
    };
    const int ok=cup_opening_blur_pool_run(s->renderer.blur_temporary,r,b,x->scene->epoch,x->scene->frame,
        x->component,x->source.texture,x->destination.texture,src,dst,protected,
        sizeof protected/sizeof *protected,blur_current,&scope);
    *r=prior;
    *b=prior_submit;
    return ok;
}

static int step(void *v,const CupOpeningChainStep *x,CupOpeningRasterSurface *out)
{
    CupOpeningEffectTargets3ds *s=v;
    if (!s || s->busy || !x || !out || !active(s,x->scene,x->plan,s->issued.count==2) || s->pass->scanout->staged.frame) return 0;
    const unsigned count=s->issued.count;
    if (x->index!=s->consumed || x->index>=(count?count:1) ||
        x->effect!=(count?s->issued.order[x->index]:0)) return 0;
    const int inner=x->index==0 && count==2;
    const CupOpeningRasterSurface src=x->index?s->intermediate:s->source;
    CupOpeningRasterSurface dst=inner?s->intermediate:s->destination;
    if (!same_target(x->source,x->index?s->issued.intermediate:s->issued.source) ||
        !same_target(x->destination,inner?s->issued.intermediate:s->issued.destination)) return 0;
    s->busy=1;
    int ok=0;
    if (x->effect==CUP_OPENING_EFFECT_BLUR) {
        ok=draw_blur(s,x,&src,&dst);
    } else if (!x->effect) {
        uint32_t proof=0;
        ok=s->pass->attest_plain(s->pass->ops.source_context,x->scene,&proof)==1 &&
            active(s,x->scene,x->plan,0) && !s->pass->scanout->staged.frame &&
            cup_opening_copy_identity_rgba(&src,&dst,proof);
    } else if (x->effect==CUP_OPENING_EFFECT_GRAIN) {
        ok=draw_grain(s,x,&src,&dst);
    }
    s->busy=0;
    if (!ok || s->pass->cpu->busy || s->pass->cpu->current || s->pass->scanout->staged.frame || !active(s,x->scene,x->plan,count==2)) {
        s->failed=1;
        return 0;
    }
    ++s->consumed;
    *out=dst;
    return 1;
}
static int view(void *v,const CupOpeningSceneTargets *t,const CupOpeningChainTarget *target,
                const CupOpeningRasterSurface *r)
{
    CupOpeningEffectTargets3ds *s=v;
    if (!s || s->busy || !target || !r ||
        !active(s,t,&s->issued,s->leased)) return 0;
    if (s->leased && s->consumed==1 && same_target(*target,s->issued.intermediate))
        return same_view(r,&s->intermediate);
    return s->consumed==(s->issued.count?s->issued.count:1) &&
        same_target(*target,s->issued.destination) && same_view(r,&s->destination);
}
static int retire(void *v,const CupOpeningSceneTargets *t,uint32_t lease)
{
    CupOpeningEffectTargets3ds *s=v;
    /* Do not ask the world/camera if it is still valid: failure is precisely
     * when the retained intermediate also has to be released. */
    if (!s || s->owner!=s || s->busy || !s->leased || !lease ||
        s->issued.intermediate_lease!=lease || !t ||
        t!=&s->pass->scanout->scene->targets) return 0;
    s->leased=0;
    return 1;
}

int cup_opening_effect_targets_3ds_bind_live(CupOpeningEffectTargets3ds *s,CupOpeningCameraPass3ds *p,
    CupOpeningTargets3ds *r,unsigned char *i,const CupOpeningRasterSurface *surface,
    const CupOpeningEffectRenderer3ds *renderer,CupOpeningChainOps *out)
{
    if (!s || s->owner || !p || p->owner!=p || p->busy || p->targets.frame || !r || r->owner!=r ||
        r->offscreen!=p->offscreen || r->scanout!=p->scanout || !p->scanout || !p->scanout->scene ||
        p->scanout->scene->owner || !p->attest_plain || !p->cpu || p->cpu->busy || p->cpu->current || p->cpu->output_context!=r ||
        p->cpu->admit_output!=cup_opening_targets_3ds_output ||
        !rows(surface) || !i || !renderer || !renderer->observe || !renderer->grain_plain || !renderer->blur || !renderer->blur_temporary ||
        renderer->blur_temporary->owner!=renderer->blur_temporary ||
        renderer->blur_temporary->wrapper==i || !renderer->blur_material ||
        !renderer->player_in_game || !renderer->player_data || !renderer->describe_target ||
        !renderer->set_target_filter || !out)
        return 0;
    *s=(CupOpeningEffectTargets3ds){.owner=s,.pass=p,.registry=r,.renderer=*renderer,
        .intermediate_texture=i,.intermediate=*surface};
    *out=(CupOpeningChainOps){.context=s,.plan=plan,.active=is_active,.step=step,.view=view,.retire=retire};
    return 1;
}

int cup_opening_effect_targets_3ds_matches(const CupOpeningChainOps *v,const CupOpeningCameraPass3ds *pass,
    const CupOpeningCameraLifecycle *lifecycle)
{
    if (!v || v->plan!=plan || v->active!=is_active || v->step!=step || v->view!=view || v->retire!=retire ||
        !lifecycle || lifecycle->owner!=lifecycle) return 0;
    const CupOpeningEffectTargets3ds *s=v->context;
    return s && s->owner==s && s->pass==pass && !s->busy && !s->leased &&
        lifecycle->blur_material && lifecycle->blur_material==s->renderer.blur_material;
}
