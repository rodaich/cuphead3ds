#include "cuphead_prefab_reference_boot.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

#define SOURCE UINT32_C(0x02000ac9)
static _Alignas(8) unsigned char arena[1024];

static uint32_t read32(const unsigned char *src)
{
    return (uint32_t)src[0] | (uint32_t)src[1]<<8 | (uint32_t)src[2]<<16 | (uint32_t)src[3]<<24;
}

static int owner_pair(unsigned char **owner, unsigned char **transform, unsigned char *parent)
{
    *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    *transform=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    return *owner && *transform && cup_u_register(*owner,*owner)
        && cup_u_register(*transform,*owner)
        && cup_u_publish_transform_parent(*transform,parent,CUP_NATIVE_TRANSFORM);
}
int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena))
        return 1;
    unsigned char *root, *root_t, *child, *child_t, *other, *other_t;
    if (!owner_pair(&root,&root_t,0) || !owner_pair(&child,&child_t,root_t)
        || !owner_pair(&other,&other_t,0))
        return 2;
    unsigned char *source=cup_rt_new(SOURCE,12);
    if (!source || !cup_u_register(source,root))
        return 3;
    CupPrefabReferenceMember members[] = {
        {root_t,root,root_t,CUP_NATIVE_TRANSFORM,4},
        {source,root,root_t,SOURCE,12},
        {child_t,child,child_t,CUP_NATIVE_TRANSFORM,4},
    };
    CupPrefabReferenceSlot slots[] = {
        {SOURCE,12,0,CUP_NATIVE_TRANSFORM}, {SOURCE,12,8,CUP_NATIVE_TRANSFORM},
    };
    CupPrefabReferenceFixup fixes[] = {{1,0,2}, {1,1,UINT32_MAX}};
    uint32_t generation=cup_rt_generation();
    source[0]=0x37; source[4]=0x8a; source[8]=0x15;
    /* Malformed last record cannot partially commit a preceding valid one. */
    fixes[1].target_index=1;
    if (cup_u_publish_prefab_reference_fixups(generation,root_t,members,3,slots,2,fixes,2)
        || source[0]!=0x37 || source[8]!=0x15)
        return 4;
    fixes[1].target_index=UINT32_MAX;
    fixes[1].slot_index=0;
    if (cup_u_publish_prefab_reference_fixups(generation,root_t,members,3,slots,2,fixes,2)
        || source[0]!=0x37 || source[8]!=0x15)
        return 5;
    fixes[1].slot_index=1;
    members[2]=(CupPrefabReferenceMember){other_t,other,other_t,CUP_NATIVE_TRANSFORM,4};
    if (cup_u_publish_prefab_reference_fixups(generation,root_t,members,3,slots,2,fixes,2)
        || source[0]!=0x37 || source[8]!=0x15)
        return 6;
    members[2]=(CupPrefabReferenceMember){child_t,child,child_t,CUP_NATIVE_TRANSFORM,4};
    members[1].payload_bytes=8;
    if (cup_u_publish_prefab_reference_fixups(generation,root_t,members,3,slots,2,fixes,2)
        || source[0]!=0x37 || source[8]!=0x15)
        return 7;
    members[1].payload_bytes=12;
    slots[1].offset=10;
    if (cup_u_publish_prefab_reference_fixups(generation,root_t,members,3,slots,2,fixes,2)
        || source[0]!=0x37 || source[8]!=0x15)
        return 8;
    slots[1].offset=8;
    /* Host positive path needs a low address (e.g. gcc -no-pie); ARM11 is 32-bit. */
    int low=(uintptr_t)child_t<=UINT32_MAX;
    if (low) {
        if (!cup_u_publish_prefab_reference_fixups(generation,root_t,members,3,slots,2,fixes,2)
            || read32(source)!=(uint32_t)(uintptr_t)child_t || read32(source+8)!=0
            || source[4]!=0x8a)
            return 9;
        unsigned char *verified_owner=0;
        if (!cup_u_read_component_gameobject(source,&verified_owner) || verified_owner!=root)
            return 10;
    } else if (cup_u_publish_prefab_reference_fixups(generation,root_t,members,3,slots,2,fixes,2)
               || source[0]!=0x37 || source[8]!=0x15) {
        return 11;
    }
    if (!cup_rt_bind_arena(arena,sizeof arena)
        || cup_u_publish_prefab_reference_fixups(generation,root_t,members,3,slots,2,fixes,2))
        return 12;
    return 0;
}
