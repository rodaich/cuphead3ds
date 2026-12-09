#include "cuphead_delegate_slot.h"
#include "cuphead_object_arena.h"

_Static_assert(ATOMIC_POINTER_LOCK_FREE == 2, "requires native lock-free pointer atomics");

int cup_delegate_slot_init(CupDelegateSlot *slot, uint32_t delegate_tag)
{
    if (!slot || delegate_tag <= 0x02000000u || delegate_tag > 0x02ffffffu)
        return 0;
    slot->tag = delegate_tag;
    slot->generation = cup_rt_generation();
    atomic_init(&slot->reference, 0);
    return 1;
}

static CupDelegateRef slot_reference(const CupDelegateSlot *slot, unsigned char *reference)
{
    return (CupDelegateRef){reference, slot->tag, slot->generation};
}

int cup_delegate_slot_prepare(const CupDelegateSlot *slot, unsigned char *reference, CupDelegateRef *out)
{
    if (!slot || !out || cup_rt_generation() != slot->generation ||
        (reference && cup_rt_typeof(reference) != slot->tag))
        return 0;
    *out = slot_reference(slot, reference);
    return 1;
}

int cup_delegate_slot_load(const CupDelegateSlot *slot, CupDelegateRef *out)
{
    if (!slot || !out)
        return 0;
    *out = slot_reference(slot, atomic_load_explicit(&slot->reference, memory_order_seq_cst));
    return 1;
}

static int scope_matches(const CupDelegateSlot *slot, CupDelegateRef value)
{
    return value.tag == slot->tag && value.generation == slot->generation;
}

int cup_delegate_slot_compare_exchange(CupDelegateSlot *slot, CupDelegateRef expected,
                                       CupDelegateRef desired, CupDelegateRef *observed)
{
    if (!slot || !observed || !scope_matches(slot, expected) || !scope_matches(slot, desired))
        return 0;
    unsigned char *previous = expected.reference;
    /* C CAS leaves previous equal to expected on success, and substitutes
     * the previously observed slot value on failure. No spurious failures. */
    (void)atomic_compare_exchange_strong_explicit(&slot->reference, &previous, desired.reference,
                                                   memory_order_seq_cst, memory_order_seq_cst);
    *observed = slot_reference(slot, previous);
    return 1;
}
