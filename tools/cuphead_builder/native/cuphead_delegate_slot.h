#ifndef CUPHEAD_DELEGATE_SLOT_H
#define CUPHEAD_DELEGATE_SLOT_H

#include <stdint.h>
#include <stdatomic.h>

/* A declared, naturally aligned atomic object, not a byte field overlaid
 * with an atomic pointer. Init is exclusive; don't copy or move live slots.
 * Arena lifetime/rebinding must be externally synchronized with all slot
 * users. This is not an atomic overlay for an arbitrary managed field. */
typedef struct {
    _Atomic(unsigned char *) reference;
    uint32_t tag;
    uint32_t generation;
} CupDelegateSlot;

/* Prepared by this API or returned by load/CAS; don't forge or modify it.
 * Preparation inspects the single-threaded arena: do it before sharing, or
 * externally serialize it with arena writes/rebinding. Atomic operations
 * on prepared refs do not read arena globals or invoke user code. */
typedef struct {
    unsigned char *reference;
    uint32_t tag;
    uint32_t generation;
} CupDelegateRef;

int cup_delegate_slot_init(CupDelegateSlot *slot, uint32_t delegate_tag);
int cup_delegate_slot_prepare(const CupDelegateSlot *slot, unsigned char *reference, CupDelegateRef *out);
int cup_delegate_slot_load(const CupDelegateSlot *slot, CupDelegateRef *out);
/* Returns 0 on invalid inputs; otherwise stores the previous reference in
 * observed regardless of match. Matches by reference identity, never by
 * delegate value equality. Both inputs must be prepared against this tag
 * and arena generation. Sequentially consistent with load and other CAS. */
int cup_delegate_slot_compare_exchange(CupDelegateSlot *slot, CupDelegateRef expected,
                                       CupDelegateRef desired, CupDelegateRef *observed);

#endif
