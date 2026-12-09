#include "cuphead_damage_event.h"
#include "cuphead_delegate.h"
#include "cuphead_object_arena.h"

enum { TARGET = 0x02000001, HANDLER, BAD };
#define CHECK(pred) do { if (!(pred)) return __LINE__; } while (0)

static CupDamageEvent event;
static unsigned char *to_remove;
static unsigned char order[8];
static unsigned count;
static int callback_status;

static void log_call(unsigned char *target, unsigned char *arg)
{
    order[count++] = (unsigned char)(*target + (arg ? *arg : 0));
}

static void remove_next(unsigned char *target, unsigned char *arg)
{
    log_call(target, arg);
    callback_status = cup_damage_event_remove(&event, to_remove);
}

#ifdef CUP_DAMAGE_EVENT_WRAP_CAS
/* Deterministically publish a prepared competitor immediately before the
 * original CAS. Both the injected and normal CAS run the real slot code.
 * This checks retry/recomputation without concurrent arena allocations. */
static int inject, injected;
static CupDelegateRef contender;
int __real_cup_delegate_slot_compare_exchange(CupDelegateSlot *, CupDelegateRef, CupDelegateRef, CupDelegateRef *);
int __wrap_cup_delegate_slot_compare_exchange(CupDelegateSlot *slot, CupDelegateRef expected,
                                              CupDelegateRef desired, CupDelegateRef *observed)
{
    if (inject) {
        CupDelegateRef old;
        inject = 0;
        if (!__real_cup_delegate_slot_compare_exchange(slot, expected, contender, &old)
            || old.reference != expected.reference)
            return 0;
        injected = 1;
    }
    return __real_cup_delegate_slot_compare_exchange(slot, expected, desired, observed);
}
#endif

int main(void)
{
    _Alignas(8) unsigned char storage[1024];
    CHECK(cup_rt_bind_arena(storage, sizeof storage));
    CHECK(cup_damage_event_init(&event, HANDLER));
    unsigned char *a = cup_rt_new(TARGET, 1);
    unsigned char *b = cup_rt_new(TARGET, 1);
    unsigned char *arg = cup_rt_new(TARGET, 1);
    CHECK(a && b && arg);
    *a = 2;
    *b = 4;
    *arg = 10;
    unsigned char *da = cup_delegate_bind(HANDLER, a, remove_next);
    unsigned char *db = cup_delegate_bind(HANDLER, b, log_call);
    unsigned char *bad = cup_delegate_bind(BAD, a, log_call);
    CHECK(da && db && bad);
    to_remove = db;

    CupDelegateRef snapshot, next;
    CHECK(cup_damage_event_read(&event, &snapshot) && snapshot.reference == 0);
    CHECK(cup_damage_event_invoke(&event, arg) && count == 0);
    CHECK(cup_damage_event_add(&event, da));
    CHECK(cup_damage_event_add(&event, db));
    CHECK(!cup_damage_event_add(&event, bad));
    CHECK(cup_damage_event_read(&event, &snapshot) && snapshot.reference);
    CHECK(cup_damage_event_add(&event, 0));
    CHECK(cup_damage_event_read(&event, &next) && next.reference == snapshot.reference);
    CHECK(cup_damage_event_invoke(&event, arg) && callback_status);
    CHECK(count == 2 && order[0] == 12 && order[1] == 14);
    CHECK(cup_damage_event_read(&event, &next) && next.reference == da);
    CHECK(cup_damage_event_remove(&event, bad) == 0);
    CHECK(cup_damage_event_remove(&event, da));
    CHECK(cup_damage_event_read(&event, &next) && next.reference == 0);

#ifdef CUP_DAMAGE_EVENT_WRAP_CAS
    /* Null -> contender races with null -> db. The retry should produce
     * contender then db; dropping either subscription fails this test. */
    CHECK(cup_delegate_slot_prepare(&event.slot, da, &contender));
    inject = 1;
    CHECK(cup_damage_event_add(&event, db) && injected);
    count = 0;
    CHECK(cup_damage_event_invoke(&event, arg));
    CHECK(count == 2 && order[0] == 12 && order[1] == 14);
    CHECK(cup_damage_event_remove(&event, da));
#endif

    CHECK(cup_damage_event_add(&event, da));
    while (cup_rt_new(TARGET, 1))
        ;
    CHECK(!cup_damage_event_add(&event, db));
    CHECK(cup_damage_event_read(&event, &next) && next.reference == da);
    CHECK(cup_rt_bind_arena(storage, sizeof storage));
    CHECK(!cup_damage_event_add(&event, 0));
    CHECK(!cup_damage_event_invoke(&event, arg));
    CHECK(cup_damage_event_init(&event, HANDLER));
    CHECK(cup_damage_event_invoke(&event, 0));
    return 0;
}
