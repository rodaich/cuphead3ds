#ifndef CUPHEAD_LIFECYCLE_H
#define CUPHEAD_LIFECYCLE_H
#include "cuphead_object_arena.h"

#define CUP_LC_ROOT UINT32_MAX
#define CUP_LC_MAX_RECORDS 4096u
#define CUP_LC_MAX_DEPTH 24u
#define CUP_LC_MAX_FIXED_STEPS 8u

typedef void (*CupLcCallback)(unsigned char *self);
typedef struct {
    CupLcCallback awake, on_enable, start, fixed_update, update, on_disable;
} CupLcCallbacks;

/* One row per graph node, with parents before children. The descriptor
 * and callback table are immutable and caller-owned for the arena lifetime. */
typedef struct {
    uint32_t type, parent;
    uint8_t active_self, enabled;
    const CupLcCallbacks *callbacks;
} CupLcNode;
typedef struct {
    const CupLcNode *nodes;
    uint32_t count;
} CupLcPlan;

typedef struct {
    unsigned char *object;
    const CupLcCallbacks *callbacks;
    uint32_t parent;
    uint8_t active_self, enabled, effective, awake, awake_running, on_enabled, started;
} CupLcRecord;

/* Caller zero-initializes the world and owns the record storage.
 * Single-owner, bounded runtime. No Unity asset, physics, coroutine,
 * destruction, execution-order attribute or garbage-collection emulation. */
typedef struct {
    CupLcRecord *records;
    uint32_t capacity, count, generation, depth;
    const CupRtPrototype *entries;
    const CupLcPlan *plans;
    uint32_t plan_count;
} CupLcWorld;

int cup_lc_init(CupLcWorld *world, CupLcRecord *records, uint32_t capacity);
/* All nodes and bindings are validated before the graph service is installed. */
int cup_lc_bind_prototypes(CupLcWorld *world, const CupRtPrototype *entries,
                           const CupLcPlan *plans, uint32_t count);
/* Synchronous hierarchy reconciliation. Reentrant callbacks are bounded. */
int cup_lc_set_active(CupLcWorld *world, unsigned char *object, int active);
int cup_lc_set_enabled(CupLcWorld *world, unsigned char *object, int enabled);
int cup_lc_is_active(const CupLcWorld *world, const unsigned char *object);
/* Caller supplies the number of fixed ticks. Start precedes the first tick;
 * clones created during a tick are admitted for the next frame. */
int cup_lc_step(CupLcWorld *world, uint32_t fixed_steps);
#endif
