#include "cuphead_damage_registry.h"
#include "cuphead_object_arena.h"

int cup_damage_registry_init(CupDamageRegistry *reg, CupDamageRegistryEntry *entries, uint32_t capacity,
                             uint32_t handler_tag, CupDamageOwnerPredicate accept_owner)
{
    if (!reg || !entries || !capacity || !accept_owner ||
        handler_tag <= 0x02000000u || handler_tag > 0x02ffffffu)
        return 0;
    *reg = (CupDamageRegistry){entries, capacity, 0, cup_rt_generation(), handler_tag, accept_owner};
    return 1;
}

static int valid_owner(CupDamageRegistry *reg, unsigned char *owner)
{
    if (!reg || !reg->entries || !reg->accept_owner)
        return 0;
    uint32_t generation = cup_rt_generation();
    if (reg->generation != generation) {
        reg->generation = generation;
        reg->count = 0;
    }
    uint32_t type = cup_rt_typeof(owner);
    return type && reg->accept_owner(type);
}

static CupDamageRegistryEntry *entry(CupDamageRegistry *reg, unsigned char *owner)
{
    for (uint32_t i = 0; i < reg->count; ++i)
        if (reg->entries[i].owner == owner)
            return &reg->entries[i];
    return 0;
}

static CupDamageRegistryEntry *live_entry(CupDamageRegistry *reg, unsigned char *owner)
{
    CupDamageRegistryEntry *e = valid_owner(reg, owner) ? entry(reg, owner) : 0;
    return e && e->live ? e : 0;
}

int cup_damage_registry_register(CupDamageRegistry *reg, unsigned char *owner)
{
    if (!valid_owner(reg, owner) || reg->count == reg->capacity || entry(reg, owner))
        return 0;
    CupDamageRegistryEntry *e = &reg->entries[reg->count];
    if (!cup_damage_event_init(&e->event, reg->handler_tag))
        return 0;
    e->owner = owner;
    e->live = 1;
    ++reg->count;
    return 1;
}

const CupDamageEvent *cup_damage_registry_lookup(CupDamageRegistry *reg, unsigned char *owner)
{
    CupDamageRegistryEntry *e = live_entry(reg, owner);
    return e ? &e->event : 0;
}

int cup_damage_registry_read(CupDamageRegistry *reg, unsigned char *owner, CupDelegateRef *snapshot)
{
    return cup_damage_event_read(cup_damage_registry_lookup(reg, owner), snapshot);
}

int cup_damage_registry_add(CupDamageRegistry *reg, unsigned char *owner, unsigned char *handler)
{
    CupDamageRegistryEntry *e = live_entry(reg, owner);
    return e && cup_damage_event_add(&e->event, handler);
}

int cup_damage_registry_remove(CupDamageRegistry *reg, unsigned char *owner, unsigned char *handler)
{
    CupDamageRegistryEntry *e = live_entry(reg, owner);
    return e && cup_damage_event_remove(&e->event, handler);
}

int cup_damage_registry_invoke(CupDamageRegistry *reg, unsigned char *owner, unsigned char *argument)
{
    return cup_damage_event_invoke(cup_damage_registry_lookup(reg, owner), argument);
}

int cup_damage_registry_destroy(CupDamageRegistry *reg, unsigned char *owner)
{
    CupDamageRegistryEntry *e = live_entry(reg, owner);
    if (!e)
        return 0;
    /* Retain a tombstone to prevent resurrection by a stale scene callback.
     * Reset the sidecar publication while the registry is quiescent. */
    if (!cup_damage_event_init(&e->event, reg->handler_tag))
        return 0;
    e->live = 0;
    return 1;
}
