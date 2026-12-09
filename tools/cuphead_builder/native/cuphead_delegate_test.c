#include "cuphead_delegate.h"
#include "cuphead_object_arena.h"

enum { TARGET = 0x02000001, HANDLER, OTHER };
#define CHECK(pred) do { if (!(pred)) return __LINE__; } while (0)

static unsigned char *subscription;
static unsigned char *to_remove;
static unsigned char log_values[16];
static unsigned used;
static int removed;

static void record(unsigned char *target, unsigned char *argument)
{
    log_values[used++] = (unsigned char)(*target + (argument ? *argument : 0));
}

static void mutate(unsigned char *target, unsigned char *argument)
{
    record(target, argument);
    removed = cup_delegate_remove(HANDLER, subscription, to_remove, &subscription);
}

int main(void)
{
    _Alignas(8) unsigned char storage[2048];
    CHECK(cup_rt_bind_arena(storage, sizeof storage));
    unsigned char *t = cup_rt_new(TARGET, 1), *u = cup_rt_new(TARGET, 1);
    unsigned char *arg = cup_rt_new(TARGET, 1);
    CHECK(t && u && arg);
    *t = 10;
    *u = 20;
    *arg = 5;

    unsigned char *a = cup_delegate_bind(HANDLER, t, record);
    unsigned char *equal_a = cup_delegate_bind(HANDLER, t, record);
    unsigned char *b = cup_delegate_bind(HANDLER, u, record);
    unsigned char *m = cup_delegate_bind(HANDLER, t, mutate);
    unsigned char *wrong = cup_delegate_bind(OTHER, t, record);
    CHECK(a && equal_a && b && m && wrong && equal_a != a);
    CHECK(!cup_delegate_bind(HANDLER, 0, record));
    CHECK(!cup_delegate_bind(HANDLER, t, 0));

    unsigned char *out = wrong;
    CHECK(cup_delegate_combine(HANDLER, 0, a, &out) && out == a);
    CHECK(cup_delegate_combine(HANDLER, a, 0, &out) && out == a);
    CHECK(!cup_delegate_combine(HANDLER, a, wrong, &out) && out == a);
    CHECK(!cup_delegate_remove(HANDLER, a, wrong, &out) && out == a);
    CHECK(!cup_delegate_invoke(HANDLER, wrong, 0));
    CHECK(!cup_delegate_invoke(HANDLER, 0, 0));

    unsigned char *ab, *aba, *abab, *ababa;
    CHECK(cup_delegate_combine(HANDLER, a, b, &ab));
    CHECK(cup_delegate_combine(HANDLER, ab, a, &aba));
    CHECK(cup_delegate_combine(HANDLER, ab, ab, &abab));
    CHECK(cup_delegate_combine(HANDLER, abab, a, &ababa));
    CHECK(cup_delegate_remove(HANDLER, ababa, aba, &out)); /* last overlapping ABA */
    CHECK(cup_delegate_invoke(HANDLER, out, arg));
    CHECK(used == 2 && log_values[0] == 15 && log_values[1] == 25);
    used = 0;
    CHECK(cup_delegate_remove(HANDLER, aba, equal_a, &out)); /* last A, not pointer identity */
    CHECK(cup_delegate_invoke(HANDLER, out, 0));
    CHECK(used == 2 && log_values[0] == 10 && log_values[1] == 20);
    CHECK(cup_delegate_remove(HANDLER, ab, m, &out) && out == ab); /* same target, different method */
    CHECK(cup_delegate_remove(HANDLER, ab, b, &out) && out == a);
    CHECK(cup_delegate_remove(HANDLER, ab, ab, &out) && out == 0);
    CHECK(cup_delegate_remove(HANDLER, a, equal_a, &out) && out == 0);

    CHECK(cup_delegate_combine(HANDLER, m, b, &subscription));
    to_remove = b;
    used = 0;
    CHECK(cup_delegate_invoke(HANDLER, subscription, arg));
    CHECK(removed && subscription == m);
    CHECK(used == 2 && log_values[0] == 15 && log_values[1] == 25);

    /* Fail without replacing output when the arena has no room to combine. */
    CHECK(cup_rt_bind_arena(storage, 128));
    t = cup_rt_new(TARGET, 1);
    a = cup_delegate_bind(HANDLER, t, record);
    b = cup_delegate_bind(HANDLER, t, record);
    CHECK(a && b);
    while (cup_rt_new(TARGET, 1))
        ;
    out = a;
    CHECK(!cup_delegate_combine(HANDLER, a, b, &out) && out == a);
    return 0;
}
