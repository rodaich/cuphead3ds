#ifndef CUPHEAD_CLOCK_ACTION_LIST_H
#define CUPHEAD_CLOCK_ACTION_LIST_H
#include <stdint.h>

#define CUP_CLOCK_ACTION UINT32_C(0x02f002c1)
#define CUP_CLOCK_ACTION_ARRAY UINT32_C(0x02d0001c)
#define CUP_CLOCK_ACTION_LIST UINT32_C(0x02000b26)

/* Scoped original CupheadTime constructor: GCFreeActionList(200, true).
 * No generic delegate thunk or multicast representation is implied. */
unsigned char *cup_clock_action_list_new(void);
int cup_clock_action_list_add(unsigned char *,unsigned char *);
typedef int (*CupClockActionEquality)(void *,const unsigned char *,const unsigned char *,int *);
int cup_clock_action_list_remove(unsigned char *,unsigned char *,CupClockActionEquality,void *);

typedef struct {
    void *context;
    /* Return 1 on normal managed return, 2 with the original caught
     * System.Exception reference, or 0 for unsupported invocation. */
    int (*invoke)(void *,unsigned char *action,unsigned char **caught);
    /* Actual original Debug.LogError(exception, null) path. */
    int (*log_error)(void *,unsigned char *exception);
} CupClockActionDispatch;
/* Callback ABI for cup_aot_clock_publish. Reads the real count and backing
 * array on each iteration, including after original callbacks mutate them. */
int cup_clock_action_list_call(void *dispatch,unsigned char *list);
#endif
