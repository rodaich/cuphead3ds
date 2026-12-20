#include "cuphead_opening_effect_targets_3ds.h"
#include "cuphead_object_arena.h"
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
        s->registry->scanout==s->pass->scanout && s->pass->cpu->output_context==s->registry &&
        !s->pass->cpu->busy && !s->pass->cpu->current &&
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
static int plan(void *v,const CupOpeningSceneTargets *t,CupOpeningChainPlan *out)
{
    CupOpeningEffectTargets3ds *s=v;
    CupOpeningRasterSurface d={0},after={0};
    if (!s || s->busy || s->leased || !out || !t || t->frame<=s->ticket.frame ||
        !frame(s,t,&d) || s->pass->scanout->staged.frame) return 0;
    const uint32_t rev=s->registry->scene_revision;
    const CupOpeningSceneTargets before=*t;
    const CupOpeningRasterSurface src=s->pass->source;
    uint8_t count=0,order[2]={0};
    s->busy=1;
    const int observed=s->renderer.observe(s->renderer.context,t,&count,order);
    s->busy=0;
    if (observed!=1 || count>2 || s->pass->scanout->staged.frame || !frame(s,t,&after) || !rev || rev!=s->registry->scene_revision ||
        t->frame!=before.frame || t->generation!=before.generation || t->epoch!=before.epoch ||
        t->effect!=before.effect || t->source!=before.source || t->destination!=before.destination ||
        !same_view(&src,&s->pass->source) || !same_view(&d,&after) ||
        (count==2 && !scratch(s,t,&d))) return 0;
    s->ticket=before;
    s->source=src;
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
        CupOpeningBlurRender *r=0;
        CupOpeningBlurSubmit *b=0;
        ok=s->renderer.blur(s->renderer.context,x,&src,&dst,&r,&b)==1 &&
            active(s,x->scene,x->plan,count==2) && r && b && !b->busy &&
            cup_opening_effect_chain_blur(x,r,b);
    } else if (!x->effect) {
        uint32_t proof=0;
        ok=s->pass->attest_plain(s->pass->ops.source_context,x->scene,&proof)==1 &&
            active(s,x->scene,x->plan,0) && !s->pass->scanout->staged.frame &&
            cup_opening_copy_identity_rgba(&src,&dst,proof);
    } else if (x->effect==CUP_OPENING_EFFECT_GRAIN) {
        ok=s->renderer.draw(s->renderer.context,x,&src,&dst)==1;
    }
    s->busy=0;
    if (!ok || s->pass->scanout->staged.frame || !active(s,x->scene,x->plan,count==2)) {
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

int cup_opening_effect_targets_3ds_bind(CupOpeningEffectTargets3ds *s,CupOpeningCameraPass3ds *p,
    CupOpeningTargets3ds *r,unsigned char *i,const CupOpeningRasterSurface *surface,
    const CupOpeningEffectRenderer3ds *renderer,CupOpeningChainOps *out)
{
    if (!s || s->owner || !p || p->owner!=p || p->busy || p->targets.frame || !r || r->owner!=r ||
        r->offscreen!=p->offscreen || r->scanout!=p->scanout || !p->scanout || !p->scanout->scene ||
        p->scanout->scene->owner || !p->attest_plain || !p->cpu || p->cpu->busy || p->cpu->current || p->cpu->output_context!=r ||
        p->cpu->admit_output!=cup_opening_targets_3ds_output ||
        !rows(surface) || !i || !renderer || !renderer->observe || !renderer->draw || !renderer->blur || !out)
        return 0;
    *s=(CupOpeningEffectTargets3ds){.owner=s,.pass=p,.registry=r,.renderer=*renderer,
        .intermediate_texture=i,.intermediate=*surface};
    *out=(CupOpeningChainOps){.context=s,.plan=plan,.active=is_active,.step=step,.view=view,.retire=retire};
    return 1;
}
