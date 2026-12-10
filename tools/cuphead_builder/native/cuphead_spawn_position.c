#include "cuphead_spawn_position.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

int cup_u_set_spawn_root_position(unsigned char *transform, const uint32_t xyz[3])
{
    unsigned char *owner = 0, *parent = 0;
    CupTransformPoseWords pose;
    if (!xyz || !cup_u_transform_is_plain(transform) ||
        !cup_u_read_component_gameobject(transform, &owner) ||
        cup_u_get_transform(owner, CUP_NATIVE_TRANSFORM) != transform ||
        !cup_u_read_transform_parent(transform, CUP_NATIVE_TRANSFORM, &parent) ||
        parent || !cup_u_read_verified_local_pose(transform, &pose))
        return 0;
    for (unsigned i = 0; i < 3; ++i) {
        if ((xyz[i] & 0x7f800000u) == 0x7f800000u)
            return 0;
        pose.position[i] = xyz[i];
    }
    /* For a root without a parent, world and local TRS are the same. The
     * registry publishes both in one operation and expires descendants. */
    return cup_u_publish_complete_world_pose(transform, &pose);
}
