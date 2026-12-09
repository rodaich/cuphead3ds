#include "cuphead_damage_registry.h"
#include "cuphead_delegate.h"
#include "cuphead_object_arena.h"

#define CHECK(pred) do { if (!(pred)) return __LINE__; } while (0)
enum { OWNER = 0x02000001, DERIVED, HANDLER, WRONG, TARGET };

static unsigned result;
static void observe(unsigned char *target, unsigned char *arg)
{
    result += *target + (arg ? *arg : 0);
}

static int accepted(uint32_t tag)
{
    return tag == OWNER || tag == DERIVED;
}

int main(void)
{
    _Alignas(8) unsigned char storage[1024];
    CupDamageRegistry reg = {0};
    CupDamageRegistryEntry entry[2];
    CHECK(cup_rt_bind_arena(storage, sizeof storage));
    CHECK(!cup_damage_registry_init(&reg, entry, 0, HANDLER, accepted));
    CHECK(!cup_damage_registry_init(&reg, entry, 2, HANDLER, 0));
    CHECK(cup_damage_registry_init(&reg, entry, 2, HANDLER, accepted));

    unsigned char *a = cup_rt_new(OWNER, 1), *b = cup_rt_new(DERIVED, 1);
    unsigned char *c = cup_rt_new(OWNER, 1), *target = cup_rt_new(TARGET, 1);
    CHECK(a && b && c && target);
    *target = 7;
    unsigned char *handler = cup_delegate_bind(HANDLER, target, observe);
    unsigned char *wrong = cup_delegate_bind(WRONG, target, observe);
    CHECK(handler && wrong);
    CHECK(!cup_damage_registry_lookup(&reg, a));
    CHECK(!cup_damage_registry_register(&reg, target));
    CHECK(!cup_damage_registry_register(&reg, 0));
    CHECK(!cup_damage_registry_add(&reg, a, handler));
    CHECK(cup_damage_registry_register(&reg, a));
    CHECK(!cup_damage_registry_register(&reg, a));
    CHECK(cup_damage_registry_register(&reg, b));
    CHECK(!cup_damage_registry_register(&reg, c));

    CupDelegateRef snapshot;
    CHECK(cup_damage_registry_read(&reg, a, &snapshot) && snapshot.reference == 0);
    CHECK(!cup_damage_registry_add(&reg, a, wrong));
    CHECK(cup_damage_registry_add(&reg, a, handler));
    CHECK(cup_damage_registry_read(&reg, a, &snapshot) && snapshot.reference == handler);
    CHECK(cup_damage_registry_invoke(&reg, b, 0) && result == 0);
    CHECK(cup_damage_registry_invoke(&reg, a, 0) && result == 7);
    CHECK(cup_damage_registry_add(&reg, b, handler));
    CHECK(cup_damage_registry_remove(&reg, a, handler));
    CHECK(cup_damage_registry_invoke(&reg, a, 0) && result == 7);
    CHECK(cup_damage_registry_invoke(&reg, b, 0) && result == 14);

    CHECK(cup_damage_registry_destroy(&reg, a));
    CHECK(!cup_damage_registry_destroy(&reg, a));
    CHECK(!cup_damage_registry_invoke(&reg, a, 0));
    CHECK(!cup_damage_registry_lookup(&reg, a));
    CHECK(!cup_damage_registry_register(&reg, a));
    CHECK(cup_delegate_invoke(snapshot.tag, snapshot.reference, 0) && result == 21);
    CHECK(cup_damage_registry_read(&reg, b, &snapshot) && snapshot.reference == handler);

    CHECK(cup_rt_bind_arena(storage, sizeof storage));
    unsigned char *again = cup_rt_new(DERIVED, 1);
    CHECK(again == a); /* same address cannot borrow the old wrapper state */
    CHECK(!cup_damage_registry_read(&reg, again, &snapshot));
    CHECK(cup_damage_registry_register(&reg, again));
    CHECK(cup_damage_registry_read(&reg, again, &snapshot) && snapshot.reference == 0);
    CHECK(cup_damage_registry_invoke(&reg, again, 0) && result == 21);
    return 0;
}
