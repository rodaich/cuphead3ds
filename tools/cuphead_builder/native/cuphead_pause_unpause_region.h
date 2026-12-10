#ifndef CUPHEAD_PAUSE_UNPAUSE_REGION_H
#define CUPHEAD_PAUSE_UNPAUSE_REGION_H
#include "cuphead_pause_enumerator.h"

/* Lowered protected region only (original Unpause IL_210a74..210aa5).
 * Caller must have completed GetEnumerator before entering. OK permits the
 * original leave target SetChildren(true); THROWN must propagate *exception
 * unchanged, and INVALID is a native integration failure, not a CLR throw.
 * Consumers must supply original dispatch and allocate the real CLR exceptions.
 * A successful callback leaves *exception null; no fallback is available. */
typedef enum {
    CUP_PAUSE_REGION_INVALID=0,
    CUP_PAUSE_REGION_OK=1,
    CUP_PAUSE_REGION_THROWN=-1
} CupPauseRegionResult;
typedef enum {
    CUP_PAUSE_REGION_NULL_RECEIVER=1,
    CUP_PAUSE_REGION_DISPOSED=2,
    CUP_PAUSE_REGION_INVALIDATED=3
} CupPauseRegionFault;
typedef struct {
    void *context;
    CupPauseRegionResult (*on_unpause)(void *,unsigned char *,unsigned char **);
    unsigned char *(*make_exception)(void *,CupPauseRegionFault);
} CupPauseUnpauseRegionServices;
CupPauseRegionResult cup_u_pause_unpause_region(uint32_t generation,
    CupPauseChildEnumerator *enumerator,const CupPauseUnpauseRegionServices *services,
    unsigned char **exception);
#endif
