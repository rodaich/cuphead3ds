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
enum { CUP_BOOT_LIFECYCLE_AWAKE=0, CUP_BOOT_LIFECYCLE_ON_ENABLE=1 };

typedef struct {
    const CupBootOrderedAwakePlan *receivers;
    const uint8_t *events; /* one exact event per receiver row */
} CupBootActivationPlan;

typedef int (*CupBootInvokeLifecycle)(void *,unsigned char *,uint32_t slot,uint32_t tag);

/* Unlike the Awake-only slice, this accepts exact Awake/OnEnable interleaving.
 * The provider authenticates which script messages are present and their
 * order; this neither infers omitted events nor dispatches Start. Validate
 * current Behaviour.enabled at each OnEnable, never substitute authored state.
 * A refusal may follow already executed callbacks; callers must not replay. */
int cup_boot_prefab_run_activation(uint32_t generation,unsigned char *cuphead,
    unsigned char *renderer,unsigned char *const *components,uint32_t component_count,
    const CupBootActivationPlan *,const CupBootOrderedAwakeServices *,CupBootInvokeLifecycle on_enable,
    CupBootCloneInvokeCuphead,void *ticket);
#endif
