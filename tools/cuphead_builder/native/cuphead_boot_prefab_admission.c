#include "cuphead_boot_prefab_admission.h"
#include "cuphead_arena_fresh_internal.h"
#include "cuphead_object_arena.h"
#include "cuphead_scene_membership.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

#define CUPHEAD_TAG UINT32_C(0x020003ed)

int cup_u_boot_prefab_admit_clone(uint32_t generation,uint32_t checkpoint,
    const CupBootPrefabActivation *source,uint32_t owner_size,const CupPrefabComponentSpec *expected,
    unsigned char *const *owners,uint32_t owner_count,unsigned char *const *components,
    uint32_t component_count,const uint8_t *excluded,uint32_t exclusion_count,unsigned char **out)
{
    if (!generation || generation!=cup_rt_generation() || !source || !owner_size || !expected ||
        !owners || !components || !excluded || !out || !owner_count ||
        owner_count>CUP_ARENA_FRESH_LIMIT/2u || component_count<owner_count ||
        component_count>CUP_ARENA_FRESH_LIMIT-owner_count || component_count!=exclusion_count ||
        source->owner_count!=owner_count || source->component_count!=component_count ||
        source->receiver_component_index>=component_count)
        return 0;
    const uint32_t receiver=source->receiver_component_index;
    if (expected[receiver].owner_index || expected[receiver].exact_native_tag!=CUPHEAD_TAG)
        return 0;

    unsigned char *transforms[owner_count];
    for (uint32_t i=0;i<owner_count;++i) {
        if (!cup_rt_payload_allocated_after(owners[i],CUP_NATIVE_GAMEOBJECT,generation,checkpoint) ||
            !cup_rt_matches_payload(owners[i],CUP_NATIVE_GAMEOBJECT,owner_size) ||
            !cup_u_is_registered_gameobject(owners[i],CUP_NATIVE_GAMEOBJECT) ||
            !(transforms[i]=cup_u_get_transform(owners[i],CUP_NATIVE_TRANSFORM)))
            return 0;
    }
    CupSceneMembershipComponent rows[component_count];
    for (uint32_t i=0;i<component_count;++i) {
        const CupPrefabComponentSpec *row=&expected[i];
        const uint32_t owner=row->owner_index, tag=row->exact_native_tag;
        unsigned char *actual=0;
        if (owner>=owner_count || excluded[i]>1 || (tag==CUPHEAD_TAG && i!=receiver) ||
            !cup_rt_payload_allocated_after(components[i],tag,generation,checkpoint) ||
            !cup_rt_matches_payload(components[i],tag,row->payload_bytes) ||
            !cup_u_read_component_gameobject(components[i],&actual) || actual!=owners[owner])
            return 0;
        rows[i]=(CupSceneMembershipComponent){components[i],transforms[owner],excluded[i]};
    }
    uint32_t active=0;
    if (!cup_u_read_transform_owner_active_in_hierarchy(transforms[0],CUP_NATIVE_TRANSFORM,&active) ||
        active!=1u || !cup_u_scene_membership_admit(generation,transforms[0],rows,component_count))
        return 0;
    *out=components[receiver];
    return 1;
}
