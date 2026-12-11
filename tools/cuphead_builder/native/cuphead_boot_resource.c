#include "cuphead_boot_resource.h"
#include "cuphead_boot_statics.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#include "cuphead_scene_membership.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

#define CUPHEAD_TYPE UINT32_C(0x020003ed)
static uint32_t current_generation;
static unsigned char *source_key,*source_asset,*source_owner;
static CupBootResourceClone materialize;
static void *materialize_context;
static uint8_t busy,poisoned;

static int current(void)
{
    return current_generation && cup_rt_generation()==current_generation && !busy && !poisoned;
}

static int owned_component(unsigned char *object,unsigned char **owner)
{
    return cup_u_is_registered_component(object,CUPHEAD_TYPE) &&
           cup_u_read_component_gameobject(object,owner) &&
           cup_u_is_registered_gameobject(*owner,CUP_NATIVE_GAMEOBJECT);
}

int cup_u_bind_boot_resource(uint32_t generation,unsigned char *key,unsigned char *asset,
    CupBootResourceClone clone,void *context)
{
    uint32_t count;
    unsigned char *owner=0;
    if (busy || !generation || generation!=cup_rt_generation() || generation==current_generation || !clone ||
        !cup_rt_string_length(key,&count) || !count ||
        !owned_component(asset,&owner))
        return 0;
    current_generation=generation;
    source_key=key;
    source_asset=asset;
    source_owner=owner;
    materialize=clone;
    materialize_context=context;
    poisoned=0;
    return 1;
}

int cup_u_boot_resource_load(unsigned char *key,unsigned char **asset)
{
    unsigned char *owner=0;
    if (!asset || !current() || source_key!=key || cup_rt_typeof(key)!=CUP_MANAGED_STRING_TAG ||
        !owned_component(source_asset,&owner) || owner!=source_owner)
        return 0;
    *asset=source_asset;
    return 1;
}

int cup_u_boot_resource_instantiate(unsigned char *asset,unsigned char **out)
{
    unsigned char *prototype_owner=0;
    if (!out || !current() || source_asset!=asset ||
        !owned_component(asset,&prototype_owner) || prototype_owner!=source_owner)
        return 0;
    const uint32_t generation=current_generation;
    const uint32_t checkpoint=cup_rt_allocation_checkpoint();
    unsigned char *created=0,*actor=0,*owner=0;
    busy=1;
    const int status=materialize(materialize_context,asset,&created);
    busy=0;
    if (status!=1 || generation!=cup_rt_generation() ||
        !cup_rt_payload_allocated_after(created,CUPHEAD_TYPE,generation,checkpoint) ||
        !owned_component(created,&owner) ||
        !cup_rt_payload_allocated_after(owner,CUP_NATIVE_GAMEOBJECT,generation,checkpoint) ||
        !cup_u_boot_read_current(&actor) || actor!=created ||
        !cup_u_scene_membership_is_persistent(generation,owner)) {
        poisoned=1;
        return 0;
    }
    *out=created;
    return 1;
}
