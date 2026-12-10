#include "cuphead_death_effect_instantiate.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
static _Alignas(8) unsigned char arena[1024];
static const unsigned char *asset;
static unsigned char *old_owner;
static uint32_t generation, calls, mode;

static int copy(void *ctx,const unsigned char *source,uint32_t gen,CupDeathEffectClone *reply)
{
    ++calls;
    if (ctx!=arena || source!=asset || gen!=generation || mode==1)
        return 0;
    if (mode==4) {
        unsigned char *ignored=0;
        (void)cup_u_instantiate_death_effect(asset,&ignored);
    }
    unsigned char *owner=mode==3 ? old_owner : cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *tr=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    unsigned char *fx=cup_rt_new(CUP_DEATH_EFFECT_COMPONENT,12);
    if (!owner || !tr || !fx || (mode!=3 && !cup_u_register(owner,owner)) ||
        !cup_u_register(tr,owner) || !cup_u_register(fx,owner) ||
        !cup_u_publish_transform_parent(tr,0,CUP_NATIVE_TRANSFORM))
        return 0;
    reply->component=fx;
    reply->generation=gen;
    reply->completed=mode==2 ? CUP_DEATH_CLONE_GRAPH : CUP_DEATH_CLONE_COMPLETE;
    return 1;
}
static int setup(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 0;
    generation=cup_rt_generation();
    asset=cup_rt_new(CUP_DEATH_EFFECT_COMPONENT,12);
    old_owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    return asset && old_owner && cup_u_register(old_owner,old_owner) &&
           cup_u_bind_death_effect_clone(generation,copy,arena);
}
int main(void)
{
    unsigned char *out=arena,*first=0;
    CHECK(!cup_u_bind_death_effect_clone(0,copy,arena));
    CHECK(setup() && !cup_u_instantiate_death_effect(asset,&out) && out==arena && calls==0);
    CHECK(cup_u_enroll_death_effect_prototype(generation,asset));
    CHECK(!cup_u_enroll_death_effect_prototype(generation,asset));
    mode=1;
    CHECK(!cup_u_instantiate_death_effect(asset,&out) && out==arena && calls==1);
    mode=0;
    CHECK(cup_u_instantiate_death_effect(asset,&first) && first && first!=asset && calls==2);
    CHECK(cup_u_instantiate_death_effect(asset,&out) && out && out!=first && calls==3);
    CHECK(!cup_u_enroll_death_effect_prototype(generation,out));
    mode=2;
    CHECK(!cup_u_instantiate_death_effect(asset,&out) && calls==4);
    CHECK(!cup_u_instantiate_death_effect(asset,&out) && calls==4);
    CHECK(setup() && cup_u_enroll_death_effect_prototype(generation,asset));
    mode=3;
    CHECK(!cup_u_instantiate_death_effect(asset,&out) && calls==5);
    CHECK(!cup_u_instantiate_death_effect(asset,&out) && calls==5);
    CHECK(setup() && cup_u_enroll_death_effect_prototype(generation,asset));
    mode=4;
    CHECK(!cup_u_instantiate_death_effect(asset,&out) && calls==6);
    CHECK(!cup_u_instantiate_death_effect(asset,&out) && calls==6);
    return 0;
}
