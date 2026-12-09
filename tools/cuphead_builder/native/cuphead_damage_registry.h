#ifndef CUPHEAD_DAMAGE_REGISTRY_H
#define CUPHEAD_DAMAGE_REGISTRY_H

#include "cuphead_damage_event.h"

typedef int (*CupDamageOwnerPredicate)(uint32_t arena_tag);

typedef struct {
    unsigned char *owner;
    CupDamageEvent event;
    unsigned live;
} CupDamageRegistryEntry;

typedef struct {
    CupDamageRegistryEntry *entries;
    uint32_t capacity;
    uint32_t count;
    uint32_t generation;
    uint32_t handler_tag;
    CupDamageOwnerPredicate accept_owner;
} CupDamageRegistry;

/* Caller supplies exclusive, stable entries/storage for the entire registry
 * lifetime. All registry operations and arena mutations are single-threaded
 * or externally serialized, including scene teardown and arena rebinding.
 * The scene registers allocated owner wrappers, calls destroy at wrapper
 * retirement, and provides the audited accepted-owner predicate. Arena
 * generation change drops all entries on the next operation. */
int cup_damage_registry_init(CupDamageRegistry *reg, CupDamageRegistryEntry *entries, uint32_t capacity,
                             uint32_t handler_tag, CupDamageOwnerPredicate accept_owner);
int cup_damage_registry_register(CupDamageRegistry *reg, unsigned char *owner);
/* Borrowed until owner destruction, registry reinit, or arena rebind.
 * Call add/remove/destroy through the registry, not via its borrowed event. */
const CupDamageEvent *cup_damage_registry_lookup(CupDamageRegistry *reg, unsigned char *owner);
int cup_damage_registry_read(CupDamageRegistry *reg, unsigned char *owner, CupDelegateRef *snapshot);
int cup_damage_registry_add(CupDamageRegistry *reg, unsigned char *owner, unsigned char *handler);
int cup_damage_registry_remove(CupDamageRegistry *reg, unsigned char *owner, unsigned char *handler);
int cup_damage_registry_invoke(CupDamageRegistry *reg, unsigned char *owner, unsigned char *argument);
/* Retire this wrapper permanently in the current arena generation. Does not
 * invalidate any previously captured snapshots in that same generation. */
int cup_damage_registry_destroy(CupDamageRegistry *reg, unsigned char *owner);

#endif
