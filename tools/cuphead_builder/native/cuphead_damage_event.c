#include "cuphead_damage_event.h"
#include "cuphead_delegate.h"

int cup_damage_event_init(CupDamageEvent *event, uint32_t handler_tag)
{
    return event && cup_delegate_slot_init(&event->slot, handler_tag);
}

int cup_damage_event_read(const CupDamageEvent *event, CupDelegateRef *snapshot)
{
    return event && cup_delegate_slot_load(&event->slot, snapshot);
}

static int update(CupDamageEvent *event, unsigned char *handler, int remove)
{
    CupDelegateRef checked_handler, expected;
    if (!event || !cup_delegate_slot_prepare(&event->slot, handler, &checked_handler) ||
        !cup_damage_event_read(event, &expected))
        return 0;

    for (;;) {
        unsigned char *combined;
        int ok = remove
            ? cup_delegate_remove(expected.tag, expected.reference, checked_handler.reference, &combined)
            : cup_delegate_combine(expected.tag, expected.reference, checked_handler.reference, &combined);
        CupDelegateRef desired, observed;
        if (!ok || !cup_delegate_slot_prepare(&event->slot, combined, &desired) ||
            !cup_delegate_slot_compare_exchange(&event->slot, expected, desired, &observed))
            return 0;
        if (observed.reference == expected.reference)
            return 1;
        /* Recompute against the winner's immutable snapshot; do not replace
         * a concurrent publication with the result of a stale read. */
        expected = observed;
    }
}

int cup_damage_event_add(CupDamageEvent *event, unsigned char *handler)
{
    return update(event, handler, 0);
}

int cup_damage_event_remove(CupDamageEvent *event, unsigned char *handler)
{
    return update(event, handler, 1);
}

int cup_damage_event_invoke(const CupDamageEvent *event, unsigned char *argument)
{
    CupDelegateRef snapshot, checked;
    if (!cup_damage_event_read(event, &snapshot) ||
        !cup_delegate_slot_prepare(&event->slot, snapshot.reference, &checked))
        return 0;
    return !checked.reference || cup_delegate_invoke(checked.tag, checked.reference, argument);
}
