#include "cuphead_prefab_reference_internal.h"
#include "cuphead_arena_fresh_internal.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

enum { MAX_MEMBERS = CUP_ARENA_FRESH_LIMIT, MAX_SLOTS = 128, MAX_FIXUPS = 128 };

typedef struct {
    unsigned char *destination, *target;
    uint32_t tag;
} Pending;

static int tag_valid(uint32_t tag)
{
    return tag > UINT32_C(0x02000000) && tag <= UINT32_C(0x02ffffff);
}

static int owned_transform(const unsigned char *transform, const unsigned char *owner)
{
    unsigned char *actual = 0;
    return cup_u_is_registered_component(transform, CUP_NATIVE_TRANSFORM)
        && cup_u_read_component_gameobject(transform, &actual) && actual == owner;
}

static int is_inside(const unsigned char *transform, const unsigned char *root)
{
    for (unsigned depth = 0; depth < MAX_MEMBERS; ++depth) {
        if (transform == root)
            return 1;
        unsigned char *parent = 0;
        if (!cup_u_read_transform_parent(transform, CUP_NATIVE_TRANSFORM, &parent) || !parent)
            return 0;
        transform = parent;
    }
    return 0;
}

int cup_u_publish_prefab_reference_fixups(
    uint32_t generation, const unsigned char *root,
    const CupPrefabReferenceMember *members, uint32_t member_count,
    const CupPrefabReferenceSlot *slots, uint32_t slot_count,
    const CupPrefabReferenceFixup *fixups, uint32_t fixup_count)
{
    if (!generation || generation != cup_rt_generation()
        || !root || !members || !member_count || member_count > MAX_MEMBERS)
        return 0;

    int includes_root = 0;
    for (uint32_t i = 0; i < member_count; ++i) {
        const CupPrefabReferenceMember *m = &members[i];
        if (!tag_valid(m->tag) || !cup_rt_matches_payload(m->object,m->tag,m->payload_bytes)
            || !cup_u_is_registered_gameobject(m->owner,CUP_NATIVE_GAMEOBJECT)
            || !owned_transform(m->owner_transform,m->owner)
            || !is_inside(m->owner_transform,root))
            return 0;
        if (m->tag == CUP_NATIVE_GAMEOBJECT) {
            if (m->object != m->owner)
                return 0;
        } else {
            unsigned char *owner = 0;
            if (!cup_u_read_component_gameobject(m->object,&owner) || owner != m->owner)
                return 0;
            if (m->tag == CUP_NATIVE_TRANSFORM && m->object != m->owner_transform)
                return 0;
        }
        if (m->object == root && m->tag == CUP_NATIVE_TRANSFORM)
            includes_root = 1;
        for (uint32_t j = 0; j < i; ++j)
            if (members[j].object == m->object)
                return 0;
    }
    if (!includes_root)
        return 0;
    return cup_u_apply_verified_prefab_slots(generation,members,member_count,
                                             slots,slot_count,fixups,fixup_count);
}

int cup_u_apply_verified_prefab_slots(uint32_t generation,
    const CupPrefabReferenceMember *members, uint32_t member_count,
    const CupPrefabReferenceSlot *slots, uint32_t slot_count,
    const CupPrefabReferenceFixup *fixups, uint32_t fixup_count)
{
    Pending pending[MAX_FIXUPS];
    if (!generation || generation != cup_rt_generation()
        || !members || !member_count || member_count > MAX_MEMBERS
        || slot_count > MAX_SLOTS || fixup_count > MAX_FIXUPS
        || (slot_count && !slots) || (fixup_count && !fixups))
        return 0;

    for (uint32_t i = 0; i < slot_count; ++i) {
        const CupPrefabReferenceSlot *s = &slots[i];
        if (!tag_valid(s->source_tag) || !tag_valid(s->target_tag)
            || s->source_tag == CUP_NATIVE_GAMEOBJECT || s->source_tag == CUP_NATIVE_TRANSFORM
            || s->source_payload_bytes < 4 || (s->offset & 3u)
            || s->offset > s->source_payload_bytes-4)
            return 0;
        for (uint32_t j = 0; j < i; ++j)
            if (slots[j].source_tag == s->source_tag && slots[j].offset == s->offset)
                return 0;
    }

    for (uint32_t i = 0; i < fixup_count; ++i) {
        const CupPrefabReferenceFixup *f = &fixups[i];
        if (f->source_index >= member_count || f->slot_index >= slot_count)
            return 0;
        const CupPrefabReferenceMember *m = &members[f->source_index];
        const CupPrefabReferenceSlot *s = &slots[f->slot_index];
        if (m->tag != s->source_tag || m->payload_bytes != s->source_payload_bytes)
            return 0;
        unsigned char *out = m->object + s->offset;
        if ((uintptr_t)out & 3u)
            return 0;
        unsigned char *target = 0;
        if (f->target_index != UINT32_MAX) {
            if (f->target_index >= member_count || members[f->target_index].tag != s->target_tag)
                return 0;
            target = members[f->target_index].object;
            if ((uintptr_t)target > UINT32_MAX || cup_rt_typeof(target) != s->target_tag)
                return 0;
        }
        for (uint32_t j = 0; j < i; ++j)
            if (pending[j].destination == out)
                return 0;
        pending[i].destination=out;
        pending[i].target=target;
        pending[i].tag=s->target_tag;
    }
    if (generation != cup_rt_generation())
        return 0;

    /* No callbacks or allocation, no reading caller-owned arrays after the
       first write, and all cup_rt_store_ref predicates are established above.
       Writes are limited to payload fields and cannot change arena headers. */
    for (uint32_t i = 0; i < fixup_count; ++i)
        if (!cup_rt_store_ref(pending[i].destination,pending[i].target,pending[i].tag))
            __builtin_trap();  /* impossible under the arena's single-threaded contract */
    return 1;
}
