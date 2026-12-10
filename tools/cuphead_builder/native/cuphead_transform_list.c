#include "cuphead_transform_list.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_create.h"

static int transform_reference(const unsigned char *ref)
{
    return !ref || cup_rt_typeof(ref)==CUP_NATIVE_TRANSFORM;
}

int cup_transform_default_equals(unsigned char *stored, unsigned char *query, uint32_t *equal)
{
    if (!equal || !transform_reference(stored) || !transform_reference(query))
        return 0;
    /* Mono DefaultComparer handles a CLR-null first operand before making
     * a virtual Object.Equals call. Validate the wrapper without applying
     * Unity's fake null rule in this branch. */
    if (!stored) {
        if (query)
            (void)cup_u_equal(query,query);
        *equal = !query;
    } else {
        *equal = cup_u_equal(stored,query);
    }
    return 1;
}

int cup_transform_list_contains(const CupRefList *list, unsigned char *query, uint32_t *found)
{
    if (!found || !list || list->count > list->capacity || (list->count && !list->slots)
        || !transform_reference(query))
        return 0;
    if (query)
        (void)cup_u_equal(query,query);
    for (uint32_t i=0;i<list->count;i++) {
        uint32_t equal;
        if (!cup_transform_default_equals(list->slots[i],query,&equal))
            return 0;
        if (equal) {
            *found=1;
            return 1;
        }
    }
    *found=0;
    return 1;
}

/* Confirm arena ownership and the exact inline backing ABI before access. */
int cup_transform_list_managed_contains(unsigned char *object, uint32_t tag, uint32_t capacity,
                                        unsigned char *query, uint32_t *found)
{
    if (!found || !capacity || capacity>1024 ||
        !cup_rt_matches_payload(object,tag,(uint32_t)(sizeof(CupRefList)+capacity*sizeof(unsigned char *))))
        return 0;
    CupRefList *list=(CupRefList *)object;
    if (list->capacity!=capacity || list->slots!=(unsigned char **)(object+sizeof(CupRefList)))
        return 0;
    return cup_transform_list_contains(list,query,found);
}
