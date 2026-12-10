#include "cuphead_pause_enumerator.h"
#include "cuphead_object_arena.h"
#include "cuphead_pause_children.h"
#include <stddef.h>

_Static_assert(sizeof(CupPauseChildEnumerator)==16 && _Alignof(CupPauseChildEnumerator)==4 &&
               offsetof(CupPauseChildEnumerator,list_ref)==0 && offsetof(CupPauseChildEnumerator,next)==4 &&
               offsetof(CupPauseChildEnumerator,version)==8 && offsetof(CupPauseChildEnumerator,current_ref)==12,
               "original signed Mono Enumerator ARM32 layout");

static int current_generation(uint32_t generation)
{
    return generation && generation==cup_rt_generation();
}

int cup_u_pause_enumerator_create(uint32_t generation,CupPauseChildEnumerator *out)
{
    CupPauseChildrenState list;
    if (!out || !current_generation(generation) || !cup_u_pause_children_state(&list)
        || (uintptr_t)list.list>UINT32_MAX)
        return 0;
    *out=(CupPauseChildEnumerator){(uint32_t)(uintptr_t)list.list,0,list.version,0};
    return 1;
}

CupPauseEnumeratorStatus cup_u_pause_enumerator_move_next(uint32_t generation,
    CupPauseChildEnumerator *value,uint32_t *has_value)
{
    CupPauseChildrenState list;
    if (!value || !has_value || !current_generation(generation))
        return CUP_PAUSE_ENUM_INVALID;
    // Original VerifyState takes disposed ahead of version and cursor checks.
    if (!value->list_ref)
        return CUP_PAUSE_ENUM_DISPOSED;
    if (!cup_u_pause_children_state(&list) || (uintptr_t)list.list != value->list_ref)
        return CUP_PAUSE_ENUM_INVALID;
    if (value->version!=list.version)
        return CUP_PAUSE_ENUM_VERSION_CHANGED;
    if (value->next & UINT32_C(0x80000000)) {
        *has_value=0; /* Original signed negative sentinel. */
        return CUP_PAUSE_ENUM_OK;
    }
    if (value->next>=list.count) {
        value->next=UINT32_MAX;
        *has_value=0;
        return CUP_PAUSE_ENUM_OK;
    }
    unsigned char *next=0;
    if (!cup_u_pause_children_get(value->next,&next) || (uintptr_t)next>UINT32_MAX)
        return CUP_PAUSE_ENUM_INVALID;
    value->next++;
    value->current_ref=(uint32_t)(uintptr_t)next;
    *has_value=1;
    return CUP_PAUSE_ENUM_OK;
}

int cup_u_pause_enumerator_current(uint32_t generation,const CupPauseChildEnumerator *value,
                                   unsigned char **out)
{
    if (!value || !out || !current_generation(generation))
        return 0;
    unsigned char *ref=(unsigned char *)(uintptr_t)value->current_ref;
    if (ref && !cup_rt_typeof(ref))
        return 0;
    *out=ref;
    return 1;
}

int cup_u_pause_enumerator_dispose(uint32_t generation,CupPauseChildEnumerator *value)
{
    if (!value || !current_generation(generation))
        return 0;
    value->list_ref=0;
    return 1;
}
