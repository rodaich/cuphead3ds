#ifndef CUPHEAD_PAUSE_ENUMERATOR_H
#define CUPHEAD_PAUSE_ENUMERATOR_H
#include <stdint.h>

/* Original signed Mono List<AbstractPausableComponent>.Enumerator value.
 * Generation is carried separately by the scoped runner, not inserted into
 * the managed value. A copied enumerator has an independent next position. */
typedef struct {
    uint32_t list_ref, next, version, current_ref;
} CupPauseChildEnumerator;

typedef enum {
    CUP_PAUSE_ENUM_INVALID=0,
    CUP_PAUSE_ENUM_OK=1,
    CUP_PAUSE_ENUM_DISPOSED=-1,
    CUP_PAUSE_ENUM_VERSION_CHANGED=-2
} CupPauseEnumeratorStatus;

int cup_u_pause_enumerator_create(uint32_t generation,CupPauseChildEnumerator *out);
CupPauseEnumeratorStatus cup_u_pause_enumerator_move_next(uint32_t generation,
    CupPauseChildEnumerator *enumerator,uint32_t *has_value);
/* The generic Current reads the word even after EOF, disposal or a mutation.
 * It is not the non-generic throwing IEnumerator.Current property. */
int cup_u_pause_enumerator_current(uint32_t generation,const CupPauseChildEnumerator *enumerator,
                                   unsigned char **out);
int cup_u_pause_enumerator_dispose(uint32_t generation,CupPauseChildEnumerator *enumerator);
#endif
