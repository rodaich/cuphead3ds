#ifndef CUPHEAD_REF_LIST_H
#define CUPHEAD_REF_LIST_H

#include <stdint.h>

/*
 * Fixed-capacity, single-threaded storage for a future closed List<Force>
 * binding. References are compared by identity (Force has no Equals override).
 * Backing slots are owned by the caller and must outlive the list/enumerator.
 * Zero-initialized state is an empty list without backing capacity. No GC,
 * growth, subtype checking or CLR exceptions; failure is returned explicitly.
 */
typedef struct {
    unsigned char **slots;
    uint32_t capacity;
    uint32_t count;
    uint32_t version;
} CupRefList;

typedef struct {
    const CupRefList *list;
    uint32_t version;
    uint32_t next;
} CupRefListIter;

enum {
    CUP_REF_LIST_INVALID = -1,
    CUP_REF_LIST_END = 0,
    CUP_REF_LIST_VALUE = 1
};

/* Bind once after zero-initialization. Rebinding is a mutation. */
int cup_ref_list_bind(CupRefList *list, unsigned char **slots, uint32_t capacity);
unsigned char *cup_ref_list_create(uint32_t native_type, uint32_t capacity);
uint32_t cup_ref_list_count(const CupRefList *list);
int cup_ref_list_add(CupRefList *list, unsigned char *ref);
int cup_ref_list_get(const CupRefList *list, uint32_t index, unsigned char **ref);
int cup_ref_list_contains(const CupRefList *list, const unsigned char *ref);
int cup_ref_list_remove(CupRefList *list, const unsigned char *ref);
CupRefListIter cup_ref_list_iter(const CupRefList *list);
int cup_ref_list_next(CupRefListIter *iter, unsigned char **ref);

#endif
