#ifndef CUPHEAD_TRANSFORM_LIST_H
#define CUPHEAD_TRANSFORM_LIST_H

#include "cuphead_ref_list.h"

/* Model the audited Mono default comparer on nullable Transform references:
 * the first operand is always the actual stored list element. Native registry
 * tombstones are valid Unity wrapper references in the current arena generation.
 * Non-Transform/invalid arena references return 0 without writing the output.
 * A correctly tagged but unregistered wrapper is an invariant violation and
 * traps through the Unity registry. Caller must provide a bound CupRefList
 * descriptor with live backing slots; there is no GC, growth or deferred state.
 * This helper by itself does not authorize any original metadata binding. */
int cup_transform_default_equals(unsigned char *stored, unsigned char *query, uint32_t *equal);
int cup_transform_list_contains(const CupRefList *list, unsigned char *query, uint32_t *found);

/* Adapter for the checked arena-backed closed-list ABI; no mutation/growth. */
int cup_transform_list_managed_contains(unsigned char *object, uint32_t tag, uint32_t capacity,
                                        unsigned char *query, uint32_t *found);

#endif
