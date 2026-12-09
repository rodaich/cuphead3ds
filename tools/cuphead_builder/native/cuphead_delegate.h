#ifndef CUPHEAD_DELEGATE_H
#define CUPHEAD_DELEGATE_H

#include <stdint.h>

/* Closed non-static delegates with one managed-reference argument and void
 * result. C callback thunks must use this exact ABI, and a canonical thunk
 * address per bound managed method. All handles and non-null targets must
 * be live in the current single-threaded object arena. Only these functions
 * may allocate objects with the bound delegate TypeDef tag.
 * No GC, exception translation, async dispatch, or event-field atomicity. */
typedef void (*CupDelegateCall)(unsigned char *target, unsigned char *argument);

unsigned char *cup_delegate_bind(uint32_t tag, unsigned char *target, CupDelegateCall call);
/* Return 1 on success (possibly storing null), 0 for invalid arguments or
 * exhaustion (leaving *out unchanged). Non-null inputs must have exact tag. */
int cup_delegate_combine(uint32_t tag, unsigned char *left, unsigned char *right, unsigned char **out);
int cup_delegate_remove(uint32_t tag, unsigned char *source, unsigned char *value, unsigned char **out);
/* Invokes the immutable snapshot in order. Null is not callable. */
int cup_delegate_invoke(uint32_t tag, unsigned char *snapshot, unsigned char *argument);

#endif
