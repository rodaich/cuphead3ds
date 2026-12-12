#include "cuphead_boot_noise.h"
#include "cuphead_boot_statics.h"
#include "cuphead_object_arena.h"
#include "cuphead_scene_membership.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

#define CUPHEAD 0x020003edu
#define NOISE 0x020003ceu
static int instantiating;

static int owner_of(unsigned char *component,uint32_t tag,unsigned char **owner)
{
    return cup_u_is_registered_component(component,tag) &&
        cup_u_read_component_gameobject(component,owner);
}

static unsigned char *read_reference(const unsigned char *slot)
{
    const uint32_t word=(uint32_t)slot[0] | (uint32_t)slot[1]<<8 |
        (uint32_t)slot[2]<<16 | (uint32_t)slot[3]<<24;
    return (unsigned char *)(uintptr_t)word;
}

int cup_boot_noise_install(uint32_t generation,unsigned char *cuphead,const CupBootNoiseSlot *slot,
    unsigned char *authored_prototype,CupBootNoiseInstantiate instantiate,void *context)
{
    unsigned char *current=0,*cup_owner=0,*source_owner=0,*created=0,*created_owner=0;
    if (instantiating || !generation || generation!=cup_rt_generation() || !slot || !instantiate ||
        slot->size<4u || slot->noise_offset>slot->size-4u || (slot->noise_offset&3u) ||
        !cup_rt_matches_payload(cuphead,CUPHEAD,slot->size) ||
        !cup_u_boot_read_current(&current) || cuphead!=current ||
        !owner_of(cuphead,CUPHEAD,&cup_owner) ||
        !cup_u_scene_membership_is_persistent(generation,cup_owner) ||
        !owner_of(authored_prototype,NOISE,&source_owner) ||
        read_reference(cuphead+slot->noise_offset)!=authored_prototype)
        return 0;
    const uint32_t offset=slot->noise_offset,size=slot->size;
    const uint32_t checkpoint=cup_rt_allocation_checkpoint();
    instantiating=1;
    const int created_ok=instantiate(context,authored_prototype,&created);
    instantiating=0;
    if (created_ok!=1 || generation!=cup_rt_generation() ||
        !cup_rt_matches_payload(cuphead,CUPHEAD,size) ||
        read_reference(cuphead+offset)!=authored_prototype ||
        !cup_u_boot_read_current(&current) || current!=cuphead ||
        !cup_rt_payload_allocated_after(created,NOISE,generation,checkpoint) ||
        !owner_of(created,NOISE,&created_owner) || created_owner==source_owner ||
        !cup_rt_payload_allocated_after(created_owner,CUP_NATIVE_GAMEOBJECT,generation,checkpoint) ||
        !cup_u_scene_membership_is_persistent(generation,created_owner))
        return 0;
    if (!cup_rt_store_ref(cuphead+offset,created,NOISE))
        return 0;
    unsigned char *parent=cup_u_get_transform(cup_owner,CUP_NATIVE_TRANSFORM);
    unsigned char *child=cup_u_get_transform(created_owner,CUP_NATIVE_TRANSFORM);
    if (!cup_u_scene_contains_live(generation,cuphead,CUPHEAD,parent) ||
        !cup_u_scene_contains_live(generation,created,NOISE,child))
        return 0;
    return cup_u_scene_reparent_subtree_to_persistent_identity(generation,child,parent);
}
