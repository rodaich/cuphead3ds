#include "cuphead_ref_list.h"

/* Return a unique failing line; freestanding ARM runners need no assert/libc. */
#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)

int main(void)
{
    unsigned char a = 1, b = 1, c = 2, *value = &c;
    unsigned char *slots[] = {&c, &c, &c, &c};
    CupRefList list = {0};
    CupRefListIter iter = cup_ref_list_iter(&list);
    CHECK(cup_ref_list_count(&list) == 0);
    CHECK(cup_ref_list_next(&iter, &value) == CUP_REF_LIST_END && !value);
    CHECK(!cup_ref_list_add(&list, &a));
    CHECK(!cup_ref_list_bind(&list, 0, 1));
    CHECK(cup_ref_list_bind(&list, slots, 4));
    CHECK(cup_ref_list_next(&iter, &value) == CUP_REF_LIST_INVALID);
    CHECK(!slots[0] && !slots[1] && !slots[2] && !slots[3]);

    CHECK(cup_ref_list_add(&list, &a));
    CHECK(cup_ref_list_add(&list, 0));
    CHECK(cup_ref_list_add(&list, &b));
    CHECK(cup_ref_list_add(&list, &a));
    CHECK(cup_ref_list_count(&list) == 4);
    CHECK(cup_ref_list_contains(&list, 0));
    CHECK(!cup_ref_list_contains(&list, &c));
    CHECK(cup_ref_list_get(&list, 1, &value) && !value);
    CHECK(!cup_ref_list_get(&list, 4, &value) && !value);
    iter = cup_ref_list_iter(&list);
    CHECK(!cup_ref_list_add(&list, &c));
    CHECK(!cup_ref_list_remove(&list, &c));
    CHECK(cup_ref_list_next(&iter, &value) == CUP_REF_LIST_VALUE && value == &a);

    CHECK(cup_ref_list_remove(&list, &a)); /* First duplicate only. */
    CHECK(cup_ref_list_next(&iter, &value) == CUP_REF_LIST_INVALID && !value);
    CHECK(cup_ref_list_count(&list) == 3);
    CHECK(slots[0] == 0 && slots[1] == &b && slots[2] == &a && slots[3] == 0);
    iter = cup_ref_list_iter(&list);
    CHECK(cup_ref_list_next(&iter, &value) == CUP_REF_LIST_VALUE && !value);
    CHECK(cup_ref_list_next(&iter, &value) == CUP_REF_LIST_VALUE && value == &b);
    CHECK(cup_ref_list_next(&iter, &value) == CUP_REF_LIST_VALUE && value == &a);
    CHECK(cup_ref_list_next(&iter, &value) == CUP_REF_LIST_END && !value);
    CHECK(cup_ref_list_remove(&list, 0));
    CHECK(!cup_ref_list_contains(&list, 0));
    CHECK(cup_ref_list_count(&list) == 2);
    return 0;
}
