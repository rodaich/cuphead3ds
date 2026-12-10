#include "cuphead_prefab_materialize.h"
#include "cuphead_arena_fresh_internal.h"
#include "cuphead_prefab_reference_internal.h"
#include "cuphead_unity_create.h"

typedef struct {
    const CupPrefabOwnerSpec *owners;
    const CupPrefabComponentSpec *components;
    CupPrefabOwnerBoot *owner_rows;
    CupPrefabComponentBoot *component_rows;
    uint32_t owner_count, component_count;
    uint32_t generation, slot_count, fixup_count;
    const CupPrefabReferenceSlot *slots;
    const CupPrefabReferenceFixup *fixups;
} PrefabPublication;

static int bind_fresh_slots(PrefabPublication *p, unsigned char *const *fresh, uint32_t count)
{
    CupPrefabReferenceMember members[count];
    for (uint32_t i = 0; i < p->owner_count; ++i) {
        members[i] = (CupPrefabReferenceMember){0};
        members[i].object = fresh[i];
        members[i].tag = CUP_NATIVE_GAMEOBJECT;
        members[i].payload_bytes = p->owners[i].payload_bytes;
    }
    for (uint32_t i = 0; i < p->component_count; ++i) {
        CupPrefabReferenceMember *m = &members[i + p->owner_count];
        *m = (CupPrefabReferenceMember){0};
        m->object = fresh[i + p->owner_count];
        m->tag = p->components[i].exact_native_tag;
        m->payload_bytes = p->components[i].payload_bytes;
    }
    return cup_u_apply_verified_prefab_slots(p->generation,members,count,
                                             p->slots,p->slot_count,p->fixups,p->fixup_count);
}

static int publish_structure(unsigned char *const *fresh, uint32_t count, void *context)
{
    PrefabPublication *p = context;
    if (count != p->owner_count + p->component_count)
        return 0;
    for (uint32_t i = 0; i < p->owner_count; ++i) {
        const CupPrefabOwnerSpec *src = &p->owners[i];
        CupPrefabOwnerBoot *dst = &p->owner_rows[i];
        dst->owner = fresh[i];
        dst->transform = 0;
        dst->parent_owner_index = src->parent_owner_index;
        dst->active_self = src->active_self;
        dst->transform_kind = src->transform_kind;
        dst->layer = src->layer;
        dst->authored_local_pose = &src->local_pose;
    }
    for (uint32_t i = 0; i < p->component_count; ++i) {
        const CupPrefabComponentSpec *src = &p->components[i];
        CupPrefabComponentBoot *dst = &p->component_rows[i];
        dst->owner_index = src->owner_index;
        dst->component = fresh[i + p->owner_count];
        if (src->exact_native_tag == CUP_NATIVE_TRANSFORM)
            p->owner_rows[src->owner_index].transform = dst->component;
    }
    /* No object has reached the registry. Every slot can affect only a fresh
       payload; a later structural refusal rewinds and clears the private batch. */
    if ((p->slot_count || p->fixup_count) && !bind_fresh_slots(p,fresh,count))
        return 0;
    return cup_u_register_prefab_structure(p->owner_rows, p->owner_count,
                                           p->component_rows, p->component_count);
}

int cup_u_materialize_prefab_with_fixups(uint32_t expected_generation,
    const CupPrefabOwnerSpec *owners, uint32_t owner_count,
    const CupPrefabComponentSpec *components, uint32_t component_count,
    const CupPrefabReferenceSlot *slots, uint32_t slot_count,
    const CupPrefabReferenceFixup *fixups, uint32_t fixup_count,
    unsigned char **owner_handles, unsigned char **component_handles)
{
    if (!owners || !components || !owner_handles || !component_handles ||
        !owner_count || owner_count > CUP_ARENA_FRESH_LIMIT/2 ||
        component_count < owner_count || component_count > CUP_ARENA_FRESH_LIMIT-owner_count)
        return 0;
    const uint32_t total = owner_count + component_count;
    CupPrefabOwnerBoot owner_rows[owner_count];
    CupPrefabComponentBoot component_rows[component_count];
    CupArenaFreshSpec specs[total];
    uint32_t seen[CUP_ARENA_FRESH_LIMIT/64] = {0};
    for (uint32_t i = 0; i < owner_count; ++i)
        specs[i] = (CupArenaFreshSpec){ CUP_NATIVE_GAMEOBJECT, owners[i].payload_bytes };
    for (uint32_t i = 0; i < component_count; ++i) {
        const CupPrefabComponentSpec *src = &components[i];
        const uint32_t owner = src->owner_index;
        if (owner >= owner_count || (i && components[i-1].owner_index > owner) ||
            src->exact_native_tag == CUP_NATIVE_GAMEOBJECT)
            return 0;
        if (src->exact_native_tag == CUP_NATIVE_TRANSFORM) {
            uint32_t mask = UINT32_C(1) << (owner % 32);
            if (seen[owner / 32] & mask)
                return 0;
            seen[owner / 32] |= mask;
        }
        specs[i + owner_count] = (CupArenaFreshSpec){ src->exact_native_tag, src->payload_bytes };
    }
    for (uint32_t i = 0; i < owner_count; ++i)
        if (!(seen[i/32] & (UINT32_C(1) << (i % 32))))
            return 0;
    PrefabPublication p = {owners, components, owner_rows, component_rows, owner_count, component_count,
                           expected_generation,slot_count,fixup_count,slots,fixups};
    if (!cup_rt_publish_fresh_batch(expected_generation, specs, total, publish_structure, &p))
        return 0;
    for (uint32_t i = 0; i < owner_count; ++i)
        owner_handles[i] = owner_rows[i].owner;
    for (uint32_t i = 0; i < component_count; ++i)
        component_handles[i] = component_rows[i].component;
    return 1;
}

int cup_u_materialize_prefab_structure(uint32_t expected_generation,
    const CupPrefabOwnerSpec *owners, uint32_t owner_count,
    const CupPrefabComponentSpec *components, uint32_t component_count,
    unsigned char **owner_handles, unsigned char **component_handles)
{
    return cup_u_materialize_prefab_with_fixups(expected_generation,owners,owner_count,
        components,component_count,0,0,0,0,owner_handles,component_handles);
}
