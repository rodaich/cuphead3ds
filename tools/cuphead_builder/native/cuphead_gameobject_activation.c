#include "cuphead_gameobject_activation.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"

enum { CHANGE_LIMIT=256 };
static CupGameObjectActivationServices provider;
static CupActiveChange plan[CHANGE_LIMIT], verify[CHANGE_LIMIT];
static uint32_t generation;
static int busy,poisoned,reentered;

int cup_u_bind_gameobject_activation(const CupGameObjectActivationServices *services)
{
    const uint32_t current=cup_rt_generation();
    if (busy || !current || current==generation || !services || !services->prepare || !services->commit)
        return 0;
    provider=*services;
    generation=current;
    poisoned=0;
    reentered=0;
    return 1;
}

static int same_plan(uint32_t n,uint32_t m)
{
    if (n!=m)
        return 0;
    for (uint32_t i=0;i<n;++i)
        if (plan[i].owner!=verify[i].owner ||
            plan[i].was_active_in_hierarchy!=verify[i].was_active_in_hierarchy ||
            plan[i].next_active_in_hierarchy!=verify[i].next_active_in_hierarchy)
            return 0;
    return 1;
}

int cup_u_set_gameobject_active_scoped(const unsigned char *object,uint32_t active_self)
{
    if (busy) {
        reentered=1;
        return 0;
    }
    uint32_t old,check,n,m;
    if (!generation || generation!=cup_rt_generation() || poisoned || active_self>1u ||
        !cup_u_is_registered_gameobject(object,CUP_NATIVE_GAMEOBJECT) ||
        !cup_u_read_gameobject_active_self(object,&old) ||
        !cup_u_plan_active_self(object,CUP_NATIVE_TRANSFORM,active_self,plan,CHANGE_LIMIT,&n))
        return 0;
    if (old==active_self)
        return 1;
    const uint32_t checkpoint=cup_rt_allocation_checkpoint();
    busy=1;
    const int prepared=provider.prepare(provider.context,object,old,active_self,plan,n);
    if (generation!=cup_rt_generation() || reentered || checkpoint!=cup_rt_allocation_checkpoint() ||
        !cup_u_read_gameobject_active_self(object,&check) || check!=old ||
        !cup_u_plan_active_self(object,CUP_NATIVE_TRANSFORM,active_self,verify,CHANGE_LIMIT,&m) || !same_plan(n,m)) {
        poisoned=1;
        busy=0;
        return 0;
    }
    if (!prepared) {
        busy=0;
        return 0;
    }
    if (!cup_u_publish_gameobject_active_self(object,active_self)) {
        poisoned=1;
        busy=0;
        return 0;
    }
    const int committed=provider.commit(provider.context,object,active_self,plan,n);
    if (!committed || generation!=cup_rt_generation() || reentered ||
        !cup_u_read_gameobject_active_self(object,&check) || check!=active_self)
        poisoned=1;
    busy=0;
    return !poisoned;
}
