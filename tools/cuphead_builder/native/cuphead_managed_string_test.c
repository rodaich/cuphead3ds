#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"

#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
static _Alignas(8) unsigned char storage[512];

int main(void)
{
    uint16_t first[] = {0x0041, 0x0000, 0xd83d, 0xdfa4, 0xd800};
    const uint16_t same[] = {0x0041, 0x0000, 0xd83d, 0xdfa4, 0xd800};
    uint32_t n = 88;
    uint16_t unit = 91;
    CHECK(!cup_rt_intern_string(first, 5));
    CHECK(cup_rt_bind_arena(storage, sizeof storage));
    CHECK(!cup_rt_intern_string(0, 1));
    unsigned char *a = cup_rt_intern_string(first, 5);
    CHECK(a && cup_rt_typeof(a) == CUP_MANAGED_STRING_TAG);
    CHECK(cup_rt_intern_string(same, 5) == a);
    CHECK(cup_rt_string_length(a, &n) && n == 5);
    first[0] = 0x0042;
    CHECK(cup_rt_intern_string(first, 5) != a);
    for (unsigned i = 0; i < 5; ++i)
        CHECK(cup_rt_string_char_at(a, i, &unit) && unit == same[i]);
    unit = 91;
    CHECK(!cup_rt_string_char_at(a, 5, &unit) && unit == 91);
    unsigned char *empty = cup_rt_intern_string(0, 0);
    CHECK(empty && cup_rt_intern_string(first, 0) == empty);
    CHECK(cup_rt_string_length(empty, &n) && n == 0);
    uint32_t result = 42;
    const uint16_t nul[] = {0};
    CHECK(!cup_rt_string_is_null_or_empty(0, 0));
    CHECK(cup_rt_string_is_null_or_empty(0, &result) && result == 1);
    CHECK(cup_rt_string_is_null_or_empty(empty, &result) && result == 1);
    CHECK(cup_rt_string_is_null_or_empty(a, &result) && result == 0);
    CHECK(cup_rt_string_is_null_or_empty(cup_rt_intern_string(nul, 1), &result) && result == 0);
    CHECK(cup_rt_string_is_null_or_empty(cup_rt_intern_string(same+4, 1), &result) && result == 0);
    unsigned char *forged = cup_rt_new(CUP_MANAGED_STRING_TAG, 4);
    CHECK(forged && !cup_rt_string_length(forged, &n));
    CHECK(!cup_rt_string_is_null_or_empty(forged, &result) && result == 0);
    CHECK(!cup_rt_string_is_null_or_empty(a+1, &result) && result == 0);
    CHECK(cup_rt_bind_arena(storage, sizeof storage));
    CHECK(!cup_rt_string_length(a, &n));
    CHECK(!cup_rt_string_is_null_or_empty(a, &result) && result == 0);
    CHECK(cup_rt_intern_string(same, 5) && cup_rt_intern_string(first, 5) != a);
    return 0;
}
