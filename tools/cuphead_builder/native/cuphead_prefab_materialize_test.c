#include "cuphead_prefab_materialize.h"
#include "cuphead_unity_create.h"
#include "cuphead_object_arena.h"

static _Alignas(8) unsigned char arena[512];
static _Alignas(8) unsigned char other_arena[512];

#define ACTOR_TAG UINT32_C(0x02000a1d)
#define INPUT_TAG UINT32_C(0x02000ac9)

static int accepts_actor_or_input(uint32_t tag)
{
    return tag == ACTOR_TAG || tag == INPUT_TAG;
}

static uint32_t reference_word(const unsigned char *bytes)
{
    return (uint32_t)bytes[0] | (uint32_t)bytes[1] << 8 |
           (uint32_t)bytes[2] << 16 | (uint32_t)bytes[3] << 24;
}

int main(void)
{
    static CupPrefabOwnerSpec owners[] = {
        { 4, UINT32_MAX, 1, CUP_U_TRANSFORM_PLAIN, 12,
          { {0,0,0}, {0,0,0,0x3f800000u}, {0x3f800000u,0x3f800000u,0x3f800000u} } },
        { 4, 0, 0, CUP_U_TRANSFORM_RECT, 18,
          { {0x80000000u,0,0}, {0,0,0,0x3f800000u}, {0x3f800000u,0x3f800000u,0x3f800000u} } },
    };
    static CupPrefabComponentSpec components[] = {
        { 0, INPUT_TAG, 20 }, { 0, CUP_NATIVE_TRANSFORM, 4 }, { 0, ACTOR_TAG, 36 },
        { 1, CUP_NATIVE_TRANSFORM, 4 },
    };
    static const CupPrefabReferenceSlot slots[] = {
        { INPUT_TAG,20,4,CUP_NATIVE_TRANSFORM }, { ACTOR_TAG,36,8,CUP_NATIVE_GAMEOBJECT },
        { INPUT_TAG,20,12,CUP_NATIVE_GAMEOBJECT }
    };
    static CupPrefabReferenceFixup fixups[] = { {2,0,5}, {4,1,1}, {2,2,UINT32_MAX} };
    unsigned char *out_owner[2] = {0}, *out_component[4] = {0};
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    uint32_t generation = cup_rt_generation();
    unsigned char *existing = cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    if (!existing || !cup_u_register(existing,existing)) return 2;
    existing[0] = 91;

    /* Force a late registry rejection after valid private reference writes. */
    owners[1].local_pose.rotation[3] = 0;
    if (cup_u_materialize_prefab_with_fixups(generation,owners,2,components,4,slots,3,fixups,3,
                                              out_owner,out_component) ||
        out_owner[0] || out_component[0] || existing[0] != 91 ||
        cup_rt_typeof(arena+24) || cup_u_is_registered_gameobject(arena+24,CUP_NATIVE_GAMEOBJECT) ||
        reference_word(arena+60))
        return 3;
    owners[1].local_pose.rotation[3] = 0x3f800000u;

    components[2].payload_bytes = sizeof arena;
    if (cup_u_materialize_prefab_structure(generation,owners,2,components,4,out_owner,out_component) ||
        out_owner[1] || out_component[3] || cup_rt_typeof(arena+24))
        return 4;
    components[2].payload_bytes = 36;
    fixups[1].target_index = 5; /* Transform cannot fill a GameObject slot. */
    if (cup_u_materialize_prefab_with_fixups(generation,owners,2,components,4,slots,3,fixups,3,
                                             out_owner,out_component)
        || out_owner[0] || out_component[0] || cup_rt_typeof(arena+24) || existing[0] != 91)
        return 8;
    fixups[1].target_index = 1;
    if (!cup_u_materialize_prefab_with_fixups(generation,owners,2,components,4,slots,3,fixups,3,
                                              out_owner,out_component) ||
        out_owner[0] != arena+24 || !cup_u_is_registered_gameobject(existing,CUP_NATIVE_GAMEOBJECT) ||
        !cup_u_is_registered_gameobject(out_owner[1],CUP_NATIVE_GAMEOBJECT) ||
        cup_u_get_component(out_owner[0],accepts_actor_or_input) != out_component[0] ||
        !cup_u_is_registered_component(out_component[2],ACTOR_TAG))
        return 5;
    uint32_t size = 0, active = 7;
    unsigned char *parent = 0;
    if (!cup_rt_read_payload_size(out_component[2],ACTOR_TAG,&size) || size != 36 ||
        !cup_u_read_transform_parent(out_component[3],CUP_NATIVE_TRANSFORM,&parent) ||
        parent != out_component[1] || !cup_u_read_transform_owner_active_in_hierarchy(out_component[3],
        CUP_NATIVE_TRANSFORM,&active) || active != 0)
        return 6;
    if (reference_word(out_component[0]+4) != (uintptr_t)out_component[3]
        || reference_word(out_component[2]+8) != (uintptr_t)out_owner[1]
        || reference_word(out_component[0]+12) != 0)
        return 9;
    if (!cup_rt_bind_arena(other_arena,sizeof other_arena) ||
        cup_u_is_registered_gameobject(out_owner[0],CUP_NATIVE_GAMEOBJECT) ||
        cup_u_materialize_prefab_structure(generation,owners,2,components,4,out_owner,out_component) ||
        out_owner[0] != arena+24 || cup_rt_typeof(other_arena+8))
        return 7;

    return 0;
}
