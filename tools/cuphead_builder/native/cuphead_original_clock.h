#ifndef CUPHEAD_ORIGINAL_CLOCK_H
#define CUPHEAD_ORIGINAL_CLOCK_H
#include <stdint.h>
#include "cuphead_clock_action_list.h"

typedef int (*CupClockChanged)(void *,unsigned char *);

/* Generated from the original CupheadTime closure. The original .cctor
 * provider constructs its managed DeltaObject and GCFreeActionList(200,true)
 * first, then binds them here. The event callback runs the actual original
 * GCFreeActionList.Call, not an engine-time notification or an empty stub. */
int cup_aot_clock_publish(uint32_t generation,unsigned char *delta,unsigned char *event,
                          CupClockChanged,void *context);
/* Original .cctor allocation for the verified closed-clock fields. */
int cup_aot_clock_init(CupClockActionDispatch *);
int cup_aot_clock_read_global(uint32_t *);
int cup_aot_clock_read_layer(int32_t,uint32_t *);
int cup_aot_clock_read_event(unsigned char **);
int cup_aot_clock_read_delta(unsigned char **);

/* The scoped layer setter accepts only verified enum keys. Unknown keys
 * need a general Dictionary implementation; they are never mapped to Default. */
int cup_aot_clock_set_layer(int32_t,uint32_t binary32);
int cup_aot_clock_set_global(uint32_t binary32);
int cup_aot_clock_reset(void);
#endif
