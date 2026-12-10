#include "cuphead_unity_create.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_name_internal.h"

unsigned char *cup_u_create_named_gameobject(const unsigned char *name)
{
    uint32_t size;
    if (!cup_rt_string_length(name, &size))
        return 0;
    unsigned char *owner = cup_rt_new(CUP_NATIVE_GAMEOBJECT, 4);
    unsigned char *transform = cup_rt_new(CUP_NATIVE_TRANSFORM, 4);
    if (!owner || !transform || !cup_u_register_named_gameobject(owner, transform, name))
        return 0;
    return owner;
}

int cup_u_set_player_controller_object_name(const unsigned char *receiver, const unsigned char *name)
{
    uint32_t length;
    return cup_rt_string_length(name,&length) && cup_u_commit_player_controller_object_name(receiver,name);
}
