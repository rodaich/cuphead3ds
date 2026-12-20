#include <stddef.h>
#include "cuphead_opening_effect_chain.h"
#include "cuphead_scene_membership.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
#include "cuphead_object_arena.h"

static _Alignas(8) unsigned char arena[8192];
static unsigned char source_pixels[4],intermediate_pixels[4],destination_pixels[4];
static unsigned char *source,*middle,*destination,*grain,*blur;
static CupOpeningCameraLifecycle lifecycle;
static CupOpeningFxMaterialOwner blur_owner;
static CupOpeningEffectChain chain;
static CupOpeningSceneTargets targets;
static unsigned mode,count,order[2],trace,steps,staged,released,lent;

static int query(const CupSceneComponentRow *rows,uint32_t n,uint32_t *indices,void *ctx)
{ (void)rows;(void)n;(void)indices;(void)ctx;return 0; }
static int plan(void *ctx,const CupOpeningSceneTargets *t,CupOpeningChainPlan *p)
{
    if (ctx!=&chain || t!=&targets || lent || cup_opening_effect_chain_draw(&chain,t)) return 0;
    p->generation=t->generation;p->epoch=t->epoch;p->frame=t->frame;
    p->revision=cup_u_scene_membership_world_revision(t->generation);
    p->count=count;p->order[0]=order[0];p->order[1]=order[1];
    p->source=(CupOpeningChainTarget){source,source_pixels};
    p->destination=(CupOpeningChainTarget){destination,destination_pixels};
    if (count==2u) {
        p->intermediate=(CupOpeningChainTarget){middle,mode==1u?source_pixels:intermediate_pixels};
        p->intermediate_lease=lent=47u;
    }
    return mode!=2u;
}
static int active(void *ctx,const CupOpeningSceneTargets *t,const CupOpeningChainPlan *p,int held)
{
    return ctx==&chain && t==&targets && p->frame==t->frame &&
        (!!held)==(lent!=0) && (!held || lent==p->intermediate_lease);
}
static int step(void *ctx,const CupOpeningChainStep *s,CupOpeningRasterSurface *out)
{
    if (ctx!=&chain || s->scene!=&targets || s->index!=steps ||
        s->source.texture!=(s->index?middle:source) ||
        s->destination.texture!=(count==2u&&!s->index?middle:destination) ||
        s->effect!=(count?order[steps]:0u) ||
        s->component!=(s->effect==CUP_OPENING_EFFECT_GRAIN?grain:s->effect==CUP_OPENING_EFFECT_BLUR?blur:0))
        return 0;
    unsigned char *p=s->destination.texture==middle?intermediate_pixels:destination_pixels;
    const unsigned char *input=s->source.texture==middle?intermediate_pixels:source_pixels;
    p[0]=(uint8_t)(input[0]*3u+s->effect);
    p[3]=255;
    *out=(CupOpeningRasterSurface){p,1,1,4,4};
    ++steps;
    if (mode==5u) ++targets.frame;
    trace=trace*10u+s->effect;
    return !(mode==3u && s->index==1u);
}
static int view(void *ctx,const CupOpeningSceneTargets *t,const CupOpeningChainTarget *v,
                const CupOpeningRasterSurface *p)
{
    return ctx==&chain && t==&targets && v->backing==p->rgba && p->bytes==4 &&
        (v->texture==destination || (v->texture==middle && lent));
}
static int stage(void *ctx,const CupOpeningSceneTargets *t,const CupOpeningRasterSurface *p)
{
    if (ctx!=&chain || t!=&targets || lent || p->rgba!=destination_pixels || staged) return 0;
    return ++staged;
}
static int retire(void *ctx,const CupOpeningSceneTargets *t,uint32_t id)
{
    if (ctx!=&chain || t!=&targets || lent!=id || id!=47u) return 0;
    lent=0;
    ++released;
    return mode!=4u;
}
static int next(unsigned n,unsigned a,unsigned b,unsigned failure,unsigned prior,unsigned expect,
                unsigned traces,unsigned s,unsigned r)
{
    ++targets.frame;
    count=n; order[0]=a; order[1]=b; mode=failure;
    trace=steps=staged=released=0;
    source_pixels[0]=(uint8_t)prior;
    return cup_opening_effect_chain_draw(&chain,&targets)==(int)expect &&
        !cup_opening_effect_chain_draw(&chain,&targets) && !lent && trace==traces &&
        staged==s && released==r;
}

static int disabled(void *ctx,unsigned char *p,uint32_t on)
{ return ctx==&chain && (p==grain || p==blur) && !on; }

int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    const uint32_t g=cup_rt_generation();
    unsigned char *go=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4),*tr=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    grain=cup_rt_new(CUP_START_FX_COMPONENT,96); blur=cup_rt_new(CUP_OPENING_BLUR_GAMMA,20);
    source=cup_rt_new(CUP_OPENING_CHAIN_TEXTURE,4);
    middle=cup_rt_new(CUP_OPENING_CHAIN_TEXTURE,4);
    destination=cup_rt_new(CUP_OPENING_CHAIN_TEXTURE,4);
    if (!go || !tr || !grain || !blur || !source || !middle || !destination ||
        !cup_u_register(go,go) || !cup_u_register(tr,go) || !cup_u_register(grain,go) ||
        !cup_u_register(blur,go) || !cup_u_register(source,source) || !cup_u_register(middle,middle) ||
        !cup_u_register(destination,destination) || !cup_u_publish_transform_parent(tr,0,CUP_NATIVE_TRANSFORM) ||
        !cup_u_publish_gameobject_active_self(go,1u)) return 2;
    const CupAuthoredBehaviour authored[]={{grain,CUP_START_FX_COMPONENT,1},{blur,CUP_OPENING_BLUR_GAMMA,1}};
    const CupSceneMembershipComponent rows[]={{tr,tr,0},{grain,tr,0},{blur,tr,0}};
    const CupSceneWorldRoot root={tr,rows,3};
    if (!cup_u_restore_authored_behaviour_batch(g,authored,2) ||
        !cup_u_scene_membership_publish_world(g,&root,1,query,0)) return 3;
    const uint32_t epoch=cup_u_scene_membership_world_epoch(g);
    lifecycle.owner=&lifecycle;lifecycle.generation=g;lifecycle.epoch=epoch;lifecycle.activated=1;
    lifecycle.effect=grain;lifecycle.blur=blur;lifecycle.blur_material=&blur_owner;
    const CupOpeningChainOps ops={.context=&chain,.plan=plan,.active=active,.step=step,.view=view,
                                  .stage=stage,.retire=retire};
    targets=(CupOpeningSceneTargets){g,epoch,0,grain,source,destination};
    if (!cup_opening_effect_chain_bind(&chain,&lifecycle,&ops)) return 4;
    targets.frame=1;
    if (cup_opening_effect_chain_draw(&chain,&targets) || chain.last_frame) return 5;
    lifecycle.start_frame=lifecycle.blur_start_frame=1;
    if (!next(2,2,1,0,5,1,21,1,1) || destination_pixels[0]!=52) return 6;
    if (!next(2,1,2,0,5,1,12,1,1) || destination_pixels[0]!=50) return 7;
    if (!next(2,2,2,0,5,0,0,0,1) || !next(2,1,2,1,5,0,0,0,1) ||
        !next(2,1,2,2,5,0,0,0,1) || !next(2,1,2,3,5,0,12,0,1) ||
        !next(2,1,2,4,5,0,12,0,1)) return 8;
    ++targets.frame;
    mode=5;count=2;order[0]=2;order[1]=1;trace=steps=staged=released=0;
    if (cup_opening_effect_chain_draw(&chain,&targets) || trace!=2 || staged || released!=1 || lent) return 11;
    if (!cup_u_set_behaviour_enabled_scoped(grain,CUP_START_FX_COMPONENT,0u,disabled,&chain) || !next(1,2,0,0,5,1,2,1,0)) return 9;
    if (!cup_u_set_behaviour_enabled_scoped(blur,CUP_OPENING_BLUR_GAMMA,0u,disabled,&chain) || !next(0,0,0,0,5,1,0,1,0)) return 10;
    return 0;
}
#ifdef CUP_CHAIN_ARM
void *memset(void *p,int c,size_t n)
{
    volatile unsigned char *b=p;
    for (size_t i=0;i<n;++i) b[i]=(unsigned char)c;
    return p;
}
void *memcpy(void *p,const void *q,size_t n)
{
    volatile unsigned char *b=p;
    const volatile unsigned char *a=q;
    for (size_t i=0;i<n;++i) b[i]=a[i];
    return p;
}
#endif
