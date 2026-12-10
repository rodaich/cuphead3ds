#ifndef CUPHEAD_UNITY_DESTROY_H
#define CUPHEAD_UNITY_DESTROY_H

#include <stdint.h>

#define CUP_U_DESTROY_CAPACITY 32u

typedef int (*CupDestroyScheduler)(void *context, unsigned char *owner, uint32_t generation);
typedef int (*CupDestroyLifecycle)(void *context, unsigned char *owner, uint32_t generation);

/* Single-threaded per-event-loop queue. Use only through the functions below.
 * Init/rebind must occur outside all callbacks, after engine queue disposal. */
typedef struct {
    unsigned char *pending[CUP_U_DESTROY_CAPACITY];
    CupDestroyScheduler schedule;
    CupDestroyLifecycle lifecycle;
    void *context;
    uint32_t generation, size, cursor, phase, busy;
} CupDestroyQueue;

/* Scoped adapter for Unity 2017 zero-delay Destroy(GameObject); it is not yet
 * the general Unity Destroy binding (null, delayed, asset and Component
 * receivers are unsupported). Schedule must only accept/enqueue event-loop
 * work, never dispatch lifecycle or mutate registry state inline. Lifecycle
 * runs only at end_update, and owns real destruction of the entire hierarchy,
 * all components, Unity callbacks, physics/render unregistration and other
 * scene effects. On refusal it leaves the target unchanged. A callback must
 * not re-enter or reinitialize the queue, or rebind the arena.
 * https://docs.unity3d.com/2017.4/Documentation/ScriptReference/Object.Destroy.html */
int cup_u_destroy_queue_init(CupDestroyQueue *queue, CupDestroyScheduler schedule,
                             CupDestroyLifecycle lifecycle, void *context);
int cup_u_destroy_begin_update(CupDestroyQueue *queue);
/* An identical pending request in this update is idempotent. Refusal does not
 * append a request. A successful request leaves registry state unchanged. */
int cup_u_request_destroy_gameobject(CupDestroyQueue *queue, unsigned char *owner);
/* Explicitly call after the update loop, before rendering. A refused callback
 * leaves the render gate closed; retry resumes at the same request. Previously
 * accepted lifecycle work is not rolled back. */
int cup_u_destroy_end_update(CupDestroyQueue *queue);
/* The event-loop adapter must check this before drawing. */
int cup_u_destroy_ready_to_render(const CupDestroyQueue *queue);

/* Explicitly bind the event loop's queue for the scoped one-argument C ABI.
 * The selected queue must outlive the binding. NULL clears it, except that an
 * executing callback or pending work must never be discarded/replaced. Any
 * arena generation change makes the binding stale, even if the queue storage
 * is reused; explicitly bind again. Fresh bindings require a quiescent queue. */
int cup_u_bind_active_destroy_queue(CupDestroyQueue *queue);
int cup_u_schedule_gameobject_destroy_zero_delay(unsigned char *owner);

#endif
