#include "cuphead_boot_camera_reset.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"

extern void cup_aot_06000a17(unsigned char *);
static unsigned char *target;
static uint32_t generation,phase;

static int valid(unsigned char *t,const uint32_t w[3],uint32_t p,uint32_t word)
{
    return target && target==t && generation==cup_rt_generation() && phase==p && w &&
        w[0]==word && w[1]==word && w[2]==word;
}

static int identity_rotation(const CupTransformPoseWords *p)
{
    return !p->rotation[0] && !p->rotation[1] && !p->rotation[2] && p->rotation[3]==UINT32_C(0x3f800000);
}

int cup_u_set_transform_local_position(unsigned char *t,const uint32_t w[3])
{
    if (!valid(t,w,1u,0u) || !cup_u_apply_known_transform_local_position(t,w)) return 0;
    phase=2u;
    return 1;
}

int cup_u_set_transform_local_euler_angles(unsigned char *t,const uint32_t w[3])
{
    CupTransformPoseWords p;
    if (!valid(t,w,2u,0u) || !cup_u_read_verified_local_pose(t,&p) || !identity_rotation(&p)) return 0;
    /* This rotation is already exactly the supported zero-Euler pose. Do not
       implement general Unity quaternion normalization or Euler conversion here. */
    phase=3u;
    return 1;
}

int cup_u_set_transform_local_scale(unsigned char *t,const uint32_t w[3])
{
    if (!valid(t,w,3u,UINT32_C(0x3f800000)) ||
        !cup_u_apply_known_transform_local_scale(t,w)) return 0;
    phase=4u;
    return 1;
}

int cup_boot_camera_reset_original(void *unused,unsigned char *t)
{
    (void)unused;
    CupTransformPoseWords p;
    uint32_t g=cup_rt_generation();
    if (target || !g || !cup_u_transform_is_plain(t) || !cup_u_read_verified_local_pose(t,&p) ||
        !identity_rotation(&p)) return 0;
    target=t;
    generation=g;
    phase=1u;
    cup_aot_06000a17(t);
    const int ok=phase==4u && g==cup_rt_generation();
    target=0;
    generation=phase=0;
    return ok;
}
