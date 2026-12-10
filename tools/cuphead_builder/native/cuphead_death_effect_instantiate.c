#include "cuphead_death_effect_instantiate.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

enum { SOURCE_LIMIT=8 };
static const unsigned char *sources[SOURCE_LIMIT];
static CupDeathEffectCloneService clone_service;
static void *context;
static uint32_t generation,source_count;
static int busy,reentered,poisoned;

static int source(const unsigned char *prototype,uint32_t *bytes)
{
    return cup_rt_read_payload_size(prototype,CUP_DEATH_EFFECT_COMPONENT,bytes)
        && !cup_u_is_known_component(prototype,CUP_DEATH_EFFECT_COMPONENT);
}

int cup_u_bind_death_effect_clone(uint32_t next,CupDeathEffectCloneService service,void *ctx)
{
    if (busy || !next || next!=cup_rt_generation() || next==generation || !service)
        return 0;
    generation=next;
    clone_service=service;
    context=ctx;
    source_count=0;
    poisoned=0;
    reentered=0;
    return 1;
}

int cup_u_enroll_death_effect_prototype(uint32_t current,const unsigned char *prototype)
{
    uint32_t bytes;
    if (busy || poisoned || !current || current!=generation || current!=cup_rt_generation()
        || source_count==SOURCE_LIMIT || !source(prototype,&bytes))
        return 0;
    for (uint32_t i=0;i<source_count;++i)
        if (sources[i]==prototype)
            return 0;
    sources[source_count++]=prototype;
    return 1;
}

static int transform_type(uint32_t tag) { return tag==CUP_NATIVE_TRANSFORM; }

int cup_u_instantiate_death_effect(const unsigned char *prototype,unsigned char **out)
{
    if (busy) {
        reentered=1;
        return 0;
    }
    uint32_t bytes,ix;
    if (!out || !generation || generation!=cup_rt_generation() || poisoned || !source(prototype,&bytes))
        return 0;
    for (ix=0;ix<source_count && sources[ix]!=prototype;++ix) {}
    if (ix==source_count)
        return 0;
    const uint32_t checkpoint=cup_rt_allocation_checkpoint();
    CupDeathEffectClone result={0,0,0};
    busy=1;
    const int ok=clone_service(context,prototype,generation,&result);
    busy=0;
    if (!ok && !result.component && !result.generation && !result.completed &&
        !reentered && generation==cup_rt_generation() && checkpoint==cup_rt_allocation_checkpoint())
        return 0; /* a clean preflight refusal */
    unsigned char *owner=0;
    unsigned char *parent=0;
    uint32_t source_after;
    if (ok!=1 || reentered || result.generation!=generation || generation!=cup_rt_generation()
        || result.completed!=CUP_DEATH_CLONE_COMPLETE || result.component==prototype
        || !source(prototype,&source_after) || source_after!=bytes
        || !cup_rt_matches_payload(result.component,CUP_DEATH_EFFECT_COMPONENT,bytes)
        || !cup_rt_payload_allocated_after(result.component,CUP_DEATH_EFFECT_COMPONENT,generation,checkpoint)
        || !cup_u_read_component_gameobject(result.component,&owner)
        || !cup_rt_payload_allocated_after(owner,CUP_NATIVE_GAMEOBJECT,generation,checkpoint)
        || !cup_u_read_transform_parent(cup_u_get_component(owner,transform_type),CUP_NATIVE_TRANSFORM,&parent)
        || parent) {
        poisoned=1;
        return 0;
    }
    *out=result.component;
    return 1;
}
