#include "cuphead_pause_unpause_region.h"
#include "cuphead_object_arena.h"

CupPauseRegionResult cup_u_pause_unpause_region(uint32_t generation,
    CupPauseChildEnumerator *enumerator,const CupPauseUnpauseRegionServices *services,
    unsigned char **exception)
{
    if (!generation || generation!=cup_rt_generation() || !enumerator || !exception ||
        !services || !services->on_unpause || !services->make_exception)
        return CUP_PAUSE_REGION_INVALID;
    CupPauseRegionResult result=CUP_PAUSE_REGION_INVALID;
    unsigned char *raised=0;
    for (;;) {
        uint32_t more;
        CupPauseEnumeratorStatus next=cup_u_pause_enumerator_move_next(generation,enumerator,&more);
        CupPauseRegionFault fault;
        if (next==CUP_PAUSE_ENUM_OK) {
            if (!more) {
                result=CUP_PAUSE_REGION_OK;
                break;
            }
            unsigned char *child;
            if (!cup_u_pause_enumerator_current(generation,enumerator,&child))
                break;
            if (child) {
                result=services->on_unpause(services->context,child,&raised);
                if (result==CUP_PAUSE_REGION_OK && !raised)
                    continue;
                if (result!=CUP_PAUSE_REGION_THROWN || !raised)
                    result=CUP_PAUSE_REGION_INVALID;
                break;
            }
            fault=CUP_PAUSE_REGION_NULL_RECEIVER;
        } else if (next==CUP_PAUSE_ENUM_DISPOSED) {
            fault=CUP_PAUSE_REGION_DISPOSED;
        } else if (next==CUP_PAUSE_ENUM_VERSION_CHANGED) {
            fault=CUP_PAUSE_REGION_INVALIDATED;
        } else {
            break;
        }
        raised=services->make_exception(services->context,fault);
        result=raised ? CUP_PAUSE_REGION_THROWN : CUP_PAUSE_REGION_INVALID;
        break;
    }
    /* Real constrained Mono Dispose clears l and invokes no user code. It is
     * executed before exposing a pending exception or a normal leave. If the
     * generation changed, the native invariant failed; never resume stale CLR. */
    if (!cup_u_pause_enumerator_dispose(generation,enumerator))
        return CUP_PAUSE_REGION_INVALID;
    if (result!=CUP_PAUSE_REGION_INVALID)
        *exception=raised;
    return result;
}
