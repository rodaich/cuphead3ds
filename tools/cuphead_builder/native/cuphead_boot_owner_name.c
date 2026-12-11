#include "cuphead_boot_statics.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_name_internal.h"
#include "cuphead_unity_objects.h"

#define CUPHEAD_TYPE UINT32_C(0x020003ed)

static int current_owner(const unsigned char *owner)
{
    unsigned char *cuphead=0,*live_owner=0;
    return cup_u_boot_read_current(&cuphead) && cup_rt_typeof(cuphead)==CUPHEAD_TYPE &&
        cup_u_read_component_gameobject(cuphead,&live_owner) && live_owner==owner;
}

int cup_u_read_boot_owner_name(const unsigned char *owner,unsigned char **out)
{
    const unsigned char *name=0;
    uint32_t units;
    if (!out || !current_owner(owner) || !cup_u_read_named_gameobject(owner,&name) ||
        !cup_rt_string_length(name,&units))
        return 0;
    *out=(unsigned char *)name;
    return 1;
}

int cup_u_set_boot_owner_name(const unsigned char *owner,const unsigned char *name)
{
    uint32_t units;
    return current_owner(owner) && cup_rt_string_length(name,&units) &&
           cup_u_commit_boot_gameobject_name(owner,name);
}
