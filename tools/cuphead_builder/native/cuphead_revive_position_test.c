#include "cuphead_revive_position.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"

#define CHECK(x) do { if (!(x)) return __LINE__; } while(0)
static _Alignas(8) unsigned char arena[1024];
static unsigned char *actor,*root,*child;
static const CupTransformPoseWords authored={{0,0x3f800000,0},{0,0,0,0x3f800000},{0x3f800000,0x3f800000,0x3f800000}};
static const uint32_t xyz[]={0x80000000u,0x41800000u,0xc0000000u};
static unsigned prepare_count,commit_count,mode;
static int prepare(void *context,uint32_t g,const unsigned char *transform,const CupTransformPoseWords *old,const uint32_t *desired)
{
    ++prepare_count;
    if (mode==2)
        (void)cup_u_set_revive_root_position(actor,root,xyz);
    return context==arena && g==cup_rt_generation() && transform==root && mode!=1
        && old->position[1]==0x3f800000 && desired[0]==0x80000000u && desired[1]==0x41800000u;
}
static int commit(void *context,uint32_t g,const unsigned char *transform,const CupTransformPoseWords *old,const uint32_t *desired)
{
    CupTransformPoseWords state;
    ++commit_count;
    return context==arena && g==cup_rt_generation() && transform==root && mode!=3
        && cup_u_read_complete_world_pose(root,&state) && state.position[0]==desired[0]
        && state.position[1]==desired[1] && state.rotation[3]==old->rotation[3]
        && !cup_u_read_complete_world_pose(child,&state);
}
static int setup(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 0;
    root=cup_rt_new(CUP_NATIVE_TRANSFORM,4);child=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    unsigned char *a=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4),*b=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    actor=cup_rt_new(0x02000a1d,4);
    const CupPrefabOwnerBoot owners[]={
       {a,root,UINT32_MAX,1,CUP_U_TRANSFORM_PLAIN,0,&authored},
       {b,child,0,1,CUP_U_TRANSFORM_PLAIN,0,&authored},
    };
    const CupPrefabComponentBoot components[]={{root,0},{actor,0},{child,1}};
    return root && child && a && b && actor && cup_u_register_prefab_structure(owners,2,components,3)
       && cup_u_publish_complete_world_pose(child,&authored);
}
int main(void)
{
    static const CupRevivePositionServices svc={arena,prepare,commit};
    CHECK(setup());
    CHECK(!cup_u_set_revive_root_position(actor,root,xyz));
    CHECK(cup_u_bind_revive_position(&svc));
    CHECK(!cup_u_set_revive_root_position(actor,child,xyz) && prepare_count==0 && commit_count==0);
    mode=1;
    CHECK(!cup_u_set_revive_root_position(actor,root,xyz) && prepare_count==1 && commit_count==0);
    mode=0;
    CHECK(cup_u_set_revive_root_position(actor,root,xyz) && prepare_count==2 && commit_count==1);
    CHECK(setup() && cup_u_bind_revive_position(&svc));
    mode=2;
    CHECK(!cup_u_set_revive_root_position(actor,root,xyz) && prepare_count==3 && commit_count==1);
    CHECK(!cup_u_set_revive_root_position(actor,root,xyz) && prepare_count==3);
    CHECK(setup() && cup_u_bind_revive_position(&svc));
    mode=3;
    CHECK(!cup_u_set_revive_root_position(actor,root,xyz) && prepare_count==4 && commit_count==2);
    CHECK(!cup_u_set_revive_root_position(actor,root,xyz) && prepare_count==4);
    return 0;
}
