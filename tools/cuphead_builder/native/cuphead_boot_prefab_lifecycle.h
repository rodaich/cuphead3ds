#ifndef CUPHEAD_BOOT_PREFAB_LIFECYCLE_H
#define CUPHEAD_BOOT_PREFAB_LIFECYCLE_H
#include "cuphead_boot_prefab_admission.h"

typedef struct {
    uint32_t slot,tag;
} CupBootOrderedAwakeRow;

typedef struct {
    const CupBootOrderedAwakeRow *rows;
    uint32_t count;
} CupBootOrderedAwakePlan;

typedef struct {
    void *context;
    /* Exact original Awake for this linked receiver. A component with no
     * Awake has no row. A missing implementation is a failure, not a no-op. */
    int (*invoke_component)(void *,unsigned char *,uint32_t slot,uint32_t tag);
} CupBootOrderedAwakeServices;

/* Execute the Awake slice of an independently authenticated activation
 * schedule. This helper supplies no order and does not run OnEnable.
 * Cuphead and its exact authored renderer must each appear exactly once.
 * The owner keeps the plan and component vector immutable during dispatch. */
int cup_boot_prefab_run_ordered_awake(uint32_t generation,unsigned char *cuphead,
    unsigned char *renderer,unsigned char *const *components,uint32_t component_count,
    const CupBootOrderedAwakePlan *,const CupBootOrderedAwakeServices *,
    CupBootCloneInvokeCuphead,void *ticket);
#endif
