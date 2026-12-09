#include "cuphead_damage_event.h"
#include "cuphead_delegate.h"
#include "cuphead_object_arena.h"

#ifndef CUP_CHECKED_DELEGATE_TAG
#error "The installed damage-event delegate token must be supplied"
#endif

int cup_original_damage_add(CupDamageEvent *event, unsigned char *handler);
int cup_original_damage_remove(CupDamageEvent *event, unsigned char *handler);

#define CHECK(predicate) do { if (!(predicate)) return __LINE__; } while (0)
static int callbacks;

static void observe(unsigned char *target, unsigned char *arg)
{
    if (*target == 3 && *arg == 7)
        ++callbacks;
}

int main(void)
{
    _Alignas(8) unsigned char storage[2048];
    CHECK(cup_rt_bind_arena(storage, sizeof(storage)));
    unsigned char *target = cup_rt_new(0x02dd0001u, 4);
    unsigned char *arg = cup_rt_new(0x02dd0002u, 4);
    CHECK(target && arg);
    *target = 3;
    *arg = 7;
    unsigned char *handler = cup_delegate_bind(CUP_CHECKED_DELEGATE_TAG, target, observe);
    CHECK(handler);
    CupDamageEvent event, wrong_type;
    CHECK(cup_damage_event_init(&event, CUP_CHECKED_DELEGATE_TAG));
    CHECK(cup_damage_event_init(&wrong_type, 0x02dd0003u));
    CHECK(!cup_original_damage_add(&wrong_type, handler));
    CHECK(cup_original_damage_add(&event, handler));
    CHECK(cup_original_damage_add(&event, handler));
    CHECK(cup_damage_event_invoke(&event, arg) && callbacks == 2);
    CHECK(cup_original_damage_remove(&event, handler));
    CHECK(cup_damage_event_invoke(&event, arg) && callbacks == 3);
    CHECK(cup_original_damage_remove(&event, handler));
    CHECK(cup_damage_event_invoke(&event, arg) && callbacks == 3);
    return 0;
}
