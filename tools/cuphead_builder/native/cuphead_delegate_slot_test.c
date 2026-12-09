#include "cuphead_delegate_slot.h"
#include "cuphead_delegate.h"
#include "cuphead_object_arena.h"
#ifdef CUP_DELEGATE_SLOT_THREADS
#include <pthread.h>
#endif

#define CHECK(pred) do { if (!(pred)) return __LINE__; } while (0)
enum { TARGET = 0x02000001, CALLBACK, WRONG };

static void callback(unsigned char *self, unsigned char *arg)
{
    (void)self;
    (void)arg;
}

#ifdef CUP_DELEGATE_SLOT_THREADS
typedef struct {
    CupDelegateSlot *slot;
    CupDelegateRef expected, desired, observed;
    int ok;
} Attempt;

static void *publish(void *arg)
{
    Attempt *a = arg;
    a->ok = cup_delegate_slot_compare_exchange(a->slot, a->expected, a->desired, &a->observed);
    return 0;
}
#endif

int main(void)
{
    _Alignas(8) unsigned char storage[512];
    CHECK(cup_rt_bind_arena(storage, sizeof storage));
    unsigned char *target = cup_rt_new(TARGET, 1);
    unsigned char *first = cup_delegate_bind(CALLBACK, target, callback);
    unsigned char *second = cup_delegate_bind(CALLBACK, target, callback);
    unsigned char *wrong = cup_delegate_bind(WRONG, target, callback);
    CHECK(first && second && wrong && first != second);

    CupDelegateSlot slot, wrong_slot;
    CHECK(cup_delegate_slot_init(&slot, CALLBACK));
    CHECK(cup_delegate_slot_init(&wrong_slot, WRONG));
    CupDelegateRef nil, a, b, other, old;
    CHECK(cup_delegate_slot_prepare(&slot, 0, &nil));
    CHECK(cup_delegate_slot_prepare(&slot, first, &a));
    CHECK(cup_delegate_slot_prepare(&slot, second, &b));
    CHECK(cup_delegate_slot_prepare(&wrong_slot, wrong, &other));
    CHECK(!cup_delegate_slot_prepare(&slot, wrong, &a) && a.reference == first);
    CHECK(cup_delegate_slot_load(&slot, &old) && old.reference == 0);
    CHECK(cup_delegate_slot_compare_exchange(&slot, nil, a, &old) && old.reference == 0);
    CHECK(cup_delegate_slot_compare_exchange(&slot, b, nil, &old) && old.reference == first);
    CHECK(!cup_delegate_slot_compare_exchange(&slot, a, other, &old) && old.reference == first);
    CHECK(cup_delegate_slot_load(&slot, &old) && old.reference == first);
    CHECK(cup_delegate_slot_compare_exchange(&slot, a, nil, &old) && old.reference == first);
    CHECK(cup_delegate_slot_load(&slot, &old) && old.reference == 0);

#ifdef CUP_DELEGATE_SLOT_THREADS
    /* Pre-bind every candidate. Threads race only on the declared atomic slot. */
    for (unsigned i = 0; i < 32; ++i) {
        Attempt x = {.slot = &slot, .expected = nil, .desired = a};
        Attempt y = {.slot = &slot, .expected = nil, .desired = b};
        pthread_t xt, yt;
        CHECK(!pthread_create(&xt, 0, publish, &x));
        CHECK(!pthread_create(&yt, 0, publish, &y));
        CHECK(!pthread_join(xt, 0) && !pthread_join(yt, 0) && x.ok && y.ok);
        CHECK(cup_delegate_slot_load(&slot, &old));
        if (x.observed.reference == 0) {
            CHECK(y.observed.reference == first && old.reference == first);
        } else {
            CHECK(x.observed.reference == second && y.observed.reference == 0 && old.reference == second);
        }
        CHECK(cup_delegate_slot_compare_exchange(&slot, old, nil, &old));
    }
#endif

    /* Exclusive rebind; old prepared tokens no longer match a new slot. */
    CHECK(cup_rt_bind_arena(storage, sizeof storage));
    CHECK(!cup_delegate_slot_prepare(&slot, 0, &old));
    CHECK(cup_delegate_slot_init(&slot, CALLBACK));
    CHECK(!cup_delegate_slot_compare_exchange(&slot, nil, a, &old));
    CHECK(cup_delegate_slot_load(&slot, &old) && old.reference == 0);
    return 0;
}
