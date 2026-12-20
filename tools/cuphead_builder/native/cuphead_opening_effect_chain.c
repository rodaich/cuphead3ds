#include "cuphead_opening_effect_chain.h"
#include "cuphead_object_arena.h"
#include "cuphead_scene_membership.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_create.h"

static int eligible(uint32_t g,unsigned char *r,uint32_t tag,uint32_t *out)
{
    unsigned char *go=0;
    if (!cup_u_read_component_gameobject(r,&go)) return 0;
    unsigned char *tr=cup_u_get_transform(go,CUP_NATIVE_TRANSFORM);
    uint32_t active=0,enabled=0;
    if (!cup_u_scene_contains_live(g,r,tag,tr) ||
        !cup_u_read_transform_owner_active_in_hierarchy(tr,CUP_NATIVE_TRANSFORM,&active) ||
        !cup_u_read_current_behaviour_enabled(r,&enabled)) return 0;
    *out=active && enabled;
    return 1;
}

static int world(const CupOpeningCameraLifecycle *l,const CupOpeningSceneTargets *t,uint32_t revision)
{
    return l->owner==l && l->activated && !l->failed && !l->dispatching && t->generation &&
        t->generation==l->generation && t->generation==cup_rt_generation() &&
        t->epoch && t->epoch==l->epoch && t->epoch==cup_u_scene_membership_world_epoch(t->generation) &&
        revision && revision==cup_u_scene_membership_world_revision(t->generation) && l->effect==t->effect;
}
static int mask(const CupOpeningCameraLifecycle *l,const CupOpeningSceneTargets *t,uint32_t *out)
{
    uint32_t g=0,b=0;
    if (!eligible(t->generation,l->effect,CUP_START_FX_COMPONENT,&g) ||
        !eligible(t->generation,l->blur,CUP_OPENING_BLUR_GAMMA,&b) ||
        (g && (!l->start_frame || l->start_frame>t->frame)) ||
        (b && (!l->blur_start_frame || l->blur_start_frame>t->frame))) return 0;
    *out=(g?CUP_OPENING_EFFECT_GRAIN:0u)|(b?CUP_OPENING_EFFECT_BLUR:0u);
    return 1;
}
static int target(CupOpeningChainTarget x)
{
    return x.backing && cup_rt_typeof(x.texture)==CUP_OPENING_CHAIN_TEXTURE &&
        cup_u_is_known_object(x.texture,CUP_OPENING_CHAIN_TEXTURE) && !cup_u_equal(x.texture,0);
}
static int disjoint(CupOpeningChainTarget a,CupOpeningChainTarget b)
{
    return a.texture!=b.texture && a.backing!=b.backing;
}
static int pinned(const CupOpeningSceneTargets *t,const CupOpeningChainPlan *p)
{
    return t->generation==p->generation && t->epoch==p->epoch && t->frame==p->frame &&
        t->source==p->source.texture && t->destination==p->destination.texture;
}
static int current(CupOpeningEffectChain *s,const CupOpeningSceneTargets *t,const CupOpeningChainPlan *p,int intermediate_live)
{
    return pinned(t,p) && world(s->lifecycle,t,p->revision) && target(p->source) && target(p->destination) &&
        (!intermediate_live || target(p->intermediate)) &&
        s->ops.active(s->ops.context,t,p,intermediate_live)==1 &&
        pinned(t,p) && world(s->lifecycle,t,p->revision) &&
        target(p->source) && target(p->destination) && (!intermediate_live || target(p->intermediate));
}

int cup_opening_effect_chain_bind(CupOpeningEffectChain *s,const CupOpeningCameraLifecycle *l,
                                  const CupOpeningChainOps *v)
{
    if (!s || s->owner || !l || l->owner!=l || l->failed || !l->blur_material ||
        l->generation!=cup_rt_generation() || !v || !v->plan || !v->active || !v->step ||
        !v->view || !v->stage || !v->retire) return 0;
    s->lifecycle=l;
    s->ops=*v;
    s->owner=s;
    return 1;
}

int cup_opening_effect_chain_draw(CupOpeningEffectChain *s,const CupOpeningSceneTargets *t)
{
    if (!s || s->owner!=s || s->busy || !t || !t->frame || t->frame<=s->last_frame) return 0;
    const CupOpeningCameraLifecycle *l=s->lifecycle;
    const uint32_t revision=cup_u_scene_membership_world_revision(t->generation);
    uint32_t required=0;
    if (!world(l,t,revision) || !mask(l,t,&required)) return 0;
    CupOpeningChainPlan p={0};
    CupOpeningRasterSurface final={0};
    s->busy=1;
    s->last_frame=t->frame;
    int ok=0;
    if (s->ops.plan(s->ops.context,t,&p)!=1 || p.generation!=t->generation || p.epoch!=t->epoch ||
        p.frame!=t->frame || p.revision!=revision || p.count>2u || p.source.texture!=t->source ||
        p.destination.texture!=t->destination || !disjoint(p.source,p.destination) ||
        (p.count==2u && (!p.intermediate_lease || !disjoint(p.source,p.intermediate) ||
                         !disjoint(p.intermediate,p.destination))) ||
        (p.count!=2u && (p.intermediate_lease || p.intermediate.backing || p.intermediate.texture)) ||
        !current(s,t,&p,p.count==2u)) goto cleanup;
    uint32_t observed=0,again=0;
    for (uint32_t i=0;i<p.count;++i) {
        const uint32_t x=p.order[i];
        if ((x!=CUP_OPENING_EFFECT_GRAIN && x!=CUP_OPENING_EFFECT_BLUR) || (observed&x)) goto cleanup;
        observed|=x;
    }
    if (observed!=required || !mask(l,t,&again) || again!=required) goto cleanup;

    for (uint32_t i=0;i<(p.count?p.count:1u);++i) {
        const uint8_t kind=p.count?p.order[i]:0u;
        uint32_t live_mask=0;
        const CupOpeningChainStep step={t,&p,kind==CUP_OPENING_EFFECT_GRAIN?l->effect:
             kind==CUP_OPENING_EFFECT_BLUR?l->blur:0,
             i?p.intermediate:p.source,p.count==2u && !i?p.intermediate:p.destination,kind,(uint8_t)i};
        /* Earlier CheckResources may legitimately disable its own effect.
           Never dispatch a now-disabled later effect or add an unobserved one. */
        if (!current(s,t,&p,p.count==2u) || !mask(l,t,&live_mask) || (live_mask&~required) ||
            (kind && !(live_mask&kind)) ||
            s->ops.step(s->ops.context,&step,&final)!=1 || !current(s,t,&p,p.count==2u) || !final.rgba ||
            s->ops.view(s->ops.context,t,&step.destination,&final)!=1 || !current(s,t,&p,p.count==2u)) goto cleanup;
    }
    ok=1;
cleanup:
    if (p.intermediate_lease && s->ops.retire(s->ops.context,t,p.intermediate_lease)!=1) ok=0;
    if (ok) {
        /* Both outer targets must remain live after retiring the scratch lease. */
        void *stage_ctx=s->ops.stage_context?s->ops.stage_context:s->ops.context;
        ok=current(s,t,&p,0) && s->ops.view(s->ops.context,t,&p.destination,&final)==1 &&
            current(s,t,&p,0) && s->ops.stage(stage_ctx,t,&final)==1 && current(s,t,&p,0);
    }
    s->busy=0;
    return ok;
}
