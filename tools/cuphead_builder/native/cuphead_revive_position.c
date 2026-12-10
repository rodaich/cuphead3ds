#include "cuphead_revive_position.h"
#include "cuphead_object_arena.h"
#include "cuphead_spawn_position.h"
#include "cuphead_unity_create.h"

static CupRevivePositionServices provider;
static uint32_t generation;
static int busy,reentered,poisoned;

int cup_u_bind_revive_position(const CupRevivePositionServices *services)
{
    const uint32_t g=cup_rt_generation();
    if (!g || busy || generation==g || !services || !services->prepare || !services->commit)
        return 0;
    provider=*services;
    generation=g;
    reentered=poisoned=0;
    return 1;
}

static int same_pose(const CupTransformPoseWords *a,const CupTransformPoseWords *b)
{
    for (uint32_t n=0;n<3;++n)
        if (a->position[n]!=b->position[n] || a->scale[n]!=b->scale[n])
            return 0;
    for (uint32_t n=0;n<4;++n)
        if (a->rotation[n]!=b->rotation[n])
            return 0;
    return 1;
}
static int eligible(const unsigned char *player,unsigned char *transform,CupTransformPoseWords *pose)
{
    unsigned char *owner=0,*transform_owner=0,*parent=0;
    const uint32_t t=cup_rt_typeof(player);
    return (t==0x02000a1du || t==0x02000a99u || t==0x020009ddu) &&
        cup_u_transform_is_plain(transform) && cup_u_read_component_gameobject(player,&owner) &&
        cup_u_read_component_gameobject(transform,&transform_owner) && owner==transform_owner &&
        cup_u_get_transform(owner,CUP_NATIVE_TRANSFORM)==transform &&
        cup_u_read_transform_parent(transform,CUP_NATIVE_TRANSFORM,&parent) && !parent &&
        cup_u_read_verified_local_pose(transform,pose);
}
int cup_u_set_revive_root_position(const unsigned char *player,unsigned char *transform,const uint32_t xyz[3])
{
    if (busy) {
        reentered=1;
        return 0;
    }
    CupTransformPoseWords before,verify;
    if (!xyz || !generation || generation!=cup_rt_generation() || poisoned || !eligible(player,transform,&before))
        return 0;
    uint32_t dest[3];
    for (unsigned j=0;j<3;++j) {
        dest[j]=xyz[j];
        if ((dest[j]&0x7f800000u)==0x7f800000u)
            return 0;
    }
    uint32_t checkpoint=cup_rt_allocation_checkpoint();
    busy=1;
    const int accepted=provider.prepare(provider.context,generation,transform,&before,dest);
    if (generation!=cup_rt_generation() || reentered || checkpoint!=cup_rt_allocation_checkpoint() ||
        !eligible(player,transform,&verify) || !same_pose(&before,&verify)) {
        busy=0;
        poisoned=1;
        return 0;
    }
    if (!accepted) {
        busy=0;
        return 0;
    }
    CupTransformPoseWords desired=before;
    for (unsigned j=0;j<3;++j)
        desired.position[j]=dest[j];
    const int committed=cup_u_set_spawn_root_position(transform,dest) &&
        provider.commit(provider.context,generation,transform,&before,dest);
    if (!committed || generation!=cup_rt_generation() || reentered ||
        !eligible(player,transform,&verify) || !same_pose(&desired,&verify))
        poisoned=1;
    busy=0;
    return !poisoned;
}
