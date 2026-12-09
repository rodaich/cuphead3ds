#include "cuphead_ref_list.h"
#include <stddef.h>

int cup_ref_list_bind(CupRefList *list, unsigned char **slots, uint32_t capacity)
{
    if (!list || (capacity && (!slots || (uintptr_t)slots % _Alignof(unsigned char *))))
        return 0;
#if UINTPTR_MAX <= UINT32_MAX
    if (capacity > UINTPTR_MAX / sizeof(*slots))
        return 0;
#endif
    list->slots = slots;
    list->capacity = capacity;
    list->count = 0;
    ++list->version;
    for (uint32_t i = 0; i < capacity; ++i)
        slots[i] = 0;
    return 1;
}

uint32_t cup_ref_list_count(const CupRefList *list)
{
    return list ? list->count : 0;
}

int cup_ref_list_add(CupRefList *list, unsigned char *ref)
{
    if (!list || list->count >= list->capacity)
        return 0;
    list->slots[list->count++] = ref;
    ++list->version;
    return 1;
}

int cup_ref_list_get(const CupRefList *list, uint32_t index, unsigned char **ref)
{
    if (!ref)
        return 0;
    *ref = 0;
    if (!list || index >= list->count)
        return 0;
    *ref = list->slots[index];
    return 1;
}

int cup_ref_list_contains(const CupRefList *list, const unsigned char *ref)
{
    for (uint32_t i = 0; i < cup_ref_list_count(list); ++i)
        if (list->slots[i] == ref)
            return 1;
    return 0;
}

int cup_ref_list_remove(CupRefList *list, const unsigned char *ref)
{
    uint32_t count = cup_ref_list_count(list);
    uint32_t i = 0;
    while (i < count && list->slots[i] != ref)
        ++i;
    if (i == count)
        return 0;
    for (; i + 1 < count; ++i)
        list->slots[i] = list->slots[i + 1];
    list->slots[--list->count] = 0;
    ++list->version;
    return 1;
}

CupRefListIter cup_ref_list_iter(const CupRefList *list)
{
    return (CupRefListIter){list, list ? list->version : 0, 0};
}

int cup_ref_list_next(CupRefListIter *iter, unsigned char **ref)
{
    if (!ref)
        return CUP_REF_LIST_INVALID;
    *ref = 0;
    if (!iter || !iter->list || iter->version != iter->list->version)
        return CUP_REF_LIST_INVALID;
    if (iter->next >= iter->list->count)
        return CUP_REF_LIST_END;
    *ref = iter->list->slots[iter->next++];
    return CUP_REF_LIST_VALUE;
}

/* Single allocation keeps typed header, descriptor and slots in the arena.
 * The capacity is a native budget; this is not a CLR grow-on-demand allocator. */
#include "cuphead_object_arena.h"

unsigned char *cup_ref_list_create(uint32_t native_type, uint32_t capacity)
{
    if (capacity > (UINT32_MAX - sizeof(CupRefList)) / sizeof(unsigned char *))
        return 0;
    uint32_t bytes = (uint32_t)(sizeof(CupRefList) + (size_t)capacity * sizeof(unsigned char *));
    unsigned char *object = cup_rt_new(native_type, bytes);
    if (!object)
        return 0;
    CupRefList *list = (CupRefList *)object;
    unsigned char **slots = (unsigned char **)(object + sizeof(*list));
    return cup_ref_list_bind(list, slots, capacity) ? object : 0;
}
