#include "cuphead_boot_camera_reset.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

static _Alignas(8) unsigned char arena[8192];
static const CupTransformPoseWords pose={{0x3f800000u,0,0},{0,0,0,0x3f800000u},{0x40000000u,0x3f800000u,0x3f800000u}};
static const CupTransformPoseWords nonidentity={{0x3f800000u,0,0},{0x3f800000u,0,0,0},{0x3f800000u,0x3f800000u,0x3f800000u}};
int cup_u_read_transform_euler_angles(const unsigned char *tr,uint32_t xyz[3])
{ (void)tr;(void)xyz;return 0; }
int cup_u_set_transform_euler_angles(unsigned char *tr,const uint32_t xyz[3])
{ (void)tr;(void)xyz;return 0; }

int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *go=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4),*tr=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    unsigned char *child_owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4),*child=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    if (!go || !tr || !child_owner || !child || !cup_u_register(go,go) || !cup_u_register(tr,go) ||
        !cup_u_register(child_owner,child_owner) || !cup_u_register(child,child_owner) ||
        !cup_u_publish_transform_kind(tr,CUP_U_TRANSFORM_PLAIN) ||
        !cup_u_publish_transform_parent(tr,0,CUP_NATIVE_TRANSFORM) ||
        !cup_u_publish_transform_parent(child,tr,CUP_NATIVE_TRANSFORM) ||
        !cup_u_publish_complete_world_pose(tr,&nonidentity) ||
        !cup_u_publish_complete_world_pose(child,&pose)) return 2;
    CupTransformPoseWords out;
    if (cup_boot_camera_reset_original(0,tr) || !cup_u_read_verified_local_pose(tr,&out) || out.position[0]!=pose.position[0])
        return 3;
    if (!cup_u_publish_complete_world_pose(tr,&pose) ||
        !cup_u_publish_complete_world_pose(child,&pose) ||
        !cup_boot_camera_reset_original(0,tr) || !cup_u_read_verified_local_pose(tr,&out) ||
        out.position[0] || out.position[1] || out.position[2] || out.rotation[3]!=0x3f800000u ||
        out.scale[0]!=0x3f800000u || cup_u_read_complete_world_pose(tr,&out) ||
        cup_u_read_complete_world_pose(child,&out) ||
        !cup_boot_camera_reset_original(0,tr)) return 4;
    return 0;
}
