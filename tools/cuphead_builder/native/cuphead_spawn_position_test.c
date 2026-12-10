#include "cuphead_spawn_position.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

static _Alignas(8) unsigned char first[1024], second[1024];
static const CupTransformPoseWords authored = {
    {0,0x3f800000u,0}, {0,0,0,0x3f800000u}, {0x40000000u,0x40400000u,0x3f800000u}
};
static const uint32_t spawn[3]={0x80000000u,0x41200000u,0xc0000000u};
static const uint32_t spawn_again[3]={0x80000000u,0x41500000u,0xc0000000u};
static const uint32_t invalid[3]={0,0x7fc00001u,0};

static int same_pose(const CupTransformPoseWords *left, const CupTransformPoseWords *right,
                     const uint32_t xyz[3])
{
    for (unsigned i=0;i<3;++i)
        if (left->position[i]!=xyz[i] || left->scale[i]!=right->scale[i])
            return 0;
    for (unsigned i=0;i<4;++i)
        if (left->rotation[i]!=right->rotation[i])
            return 0;
    return 1;
}

int main(void)
{
    if (!cup_rt_bind_arena(first,sizeof first))
        return 1;
    unsigned char *root=cup_rt_new(CUP_NATIVE_TRANSFORM,4), *child=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    unsigned char *a=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4), *b=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *detached=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    if (!root || !child || !a || !b || !detached)
        return 2;
    const CupPrefabOwnerBoot owners[]={
        {a,root,UINT32_MAX,1,CUP_U_TRANSFORM_PLAIN,0,&authored},
        {b,child,0,1,CUP_U_TRANSFORM_PLAIN,0,&authored},
    };
    const CupPrefabComponentBoot components[]={{root,0},{child,1}};
    if (!cup_u_register_prefab_structure(owners,2,components,2))
        return 3;
    CupTransformPoseWords out;
    if (cup_u_set_spawn_root_position(a,spawn) ||
        cup_u_set_spawn_root_position(detached,spawn) ||
        cup_u_set_spawn_root_position(root,0) ||
        cup_u_set_spawn_root_position(child,spawn) ||
        cup_u_set_spawn_root_position(root,invalid) ||
        !cup_u_read_verified_local_pose(child,&out) || !same_pose(&out,&authored,authored.position))
        return 4;
    if (!cup_u_set_spawn_root_position(root,spawn) ||
        !cup_u_read_complete_world_pose(root,&out) || !same_pose(&out,&authored,spawn) ||
        !cup_u_read_verified_local_pose(root,&out) || !same_pose(&out,&authored,spawn) ||
        !cup_u_read_verified_local_pose(child,&out) || !same_pose(&out,&authored,authored.position))
        return 5;
    if (!cup_u_publish_complete_world_pose(child,&authored) ||
        !cup_u_set_spawn_root_position(root,spawn) ||
        !cup_u_read_complete_world_pose(child,&out) ||
        !cup_u_set_spawn_root_position(root,spawn_again) ||
        cup_u_read_complete_world_pose(child,&out))
        return 6;
    if (!cup_u_finalize_destroy(a) || cup_u_set_spawn_root_position(root,spawn) ||
        !cup_rt_bind_arena(second,sizeof second) || cup_u_set_spawn_root_position(root,spawn))
        return 7;
    return 0;
}
