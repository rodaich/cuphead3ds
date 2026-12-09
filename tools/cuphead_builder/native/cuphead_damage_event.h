#ifndef CUPHEAD_DAMAGE_EVENT_H
#define CUPHEAD_DAMAGE_EVENT_H

#include "cuphead_delegate_slot.h"

/* Sidecar for a closed void(reference) event. Own at a stable address.
 * Initialize/reinitialize only while quiescent, once its arena is bound.
 * Keep the arena alive for this event and every captured snapshot.
 *
 * All add/remove/invoke operations use the single-threaded arena, so their
 * caller must serialize arena access across threads. Same-thread callbacks
 * can reenter and change subscriptions. A read only captures a reference;
 * it can overlap a writer without dereferencing the arena. Do not mutate
 * the embedded slot except through this API. */
typedef struct {
    CupDelegateSlot slot;
} CupDamageEvent;

int cup_damage_event_init(CupDamageEvent *event, uint32_t handler_tag);
/* 1 includes success with an empty (null) snapshot. */
int cup_damage_event_read(const CupDamageEvent *event, CupDelegateRef *snapshot);
/* Return 0 without publishing a partial transaction on invalid
 * delegate type/arena generation or allocation failure. */
int cup_damage_event_add(CupDamageEvent *event, unsigned char *handler);
int cup_damage_event_remove(CupDamageEvent *event, unsigned char *handler);
/* Empty snapshot is a successful no-op, like a guarded event raise. */
int cup_damage_event_invoke(const CupDamageEvent *event, unsigned char *argument);

#endif
