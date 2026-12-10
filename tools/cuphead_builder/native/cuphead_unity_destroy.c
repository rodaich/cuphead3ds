#include "cuphead_unity_destroy.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

enum { INITIAL = 1, UPDATING, DRAINING, RENDER_READY, BROKEN };

static int same_generation(const CupDestroyQueue *queue)
{
    return queue && queue->generation && queue->generation == cup_rt_generation();
}

static int exact_owner(const unsigned char *owner)
{
    uint32_t bytes;
    return cup_rt_read_payload_size(owner, CUP_NATIVE_GAMEOBJECT, &bytes);
}

static int live_owner(const unsigned char *owner)
{
    return exact_owner(owner) && cup_u_is_registered_gameobject(owner, CUP_NATIVE_GAMEOBJECT);
}

int cup_u_destroy_queue_init(CupDestroyQueue *queue, CupDestroyScheduler schedule,
                             CupDestroyLifecycle lifecycle, void *context)
{
    uint32_t generation = cup_rt_generation();
    if (!queue || !schedule || !lifecycle || !generation)
        return 0;
    queue->schedule = schedule;
    queue->lifecycle = lifecycle;
    queue->context = context;
    queue->generation = generation;
    queue->size = queue->cursor = queue->busy = 0;
    queue->phase = INITIAL;
    return 1;
}

int cup_u_destroy_begin_update(CupDestroyQueue *queue)
{
    if (!same_generation(queue) || queue->busy || queue->size
        || (queue->phase != INITIAL && queue->phase != RENDER_READY))
        return 0;
    queue->phase = UPDATING;
    return 1;
}

int cup_u_request_destroy_gameobject(CupDestroyQueue *queue, unsigned char *owner)
{
    if (!same_generation(queue) || queue->busy || queue->phase != UPDATING || !live_owner(owner))
        return 0;
    for (uint32_t i = 0; i < queue->size; ++i)
        if (queue->pending[i] == owner)
            return 1;
    if (queue->size == CUP_U_DESTROY_CAPACITY)
        return 0;
    queue->busy = 1;
    int accepted = queue->schedule(queue->context, owner, queue->generation);
    queue->busy = 0;
    if (!same_generation(queue) || !live_owner(owner)) {
        queue->phase = BROKEN;
        return 0;
    }
    if (!accepted)
        return 0;
    queue->pending[queue->size++] = owner;
    return 1;
}

int cup_u_destroy_end_update(CupDestroyQueue *queue)
{
    if (!same_generation(queue) || queue->busy
        || (queue->phase != UPDATING && queue->phase != DRAINING))
        return 0;
    queue->phase = DRAINING;
    while (queue->cursor < queue->size) {
        unsigned char *owner = queue->pending[queue->cursor];
        if (!exact_owner(owner)) {
            queue->phase = BROKEN;
            return 0;
        }
        /* A requested descendant may already have been finalized by an
         * earlier full-lifecycle operation in this same arena generation. */
        if (cup_u_is_registered_gameobject(owner, CUP_NATIVE_GAMEOBJECT)) {
            queue->busy = 1;
            int accepted = queue->lifecycle(queue->context, owner, queue->generation);
            queue->busy = 0;
            if (!same_generation(queue) || !exact_owner(owner)) {
                queue->phase = BROKEN;
                return 0;
            }
            int still_live = cup_u_is_registered_gameobject(owner, CUP_NATIVE_GAMEOBJECT);
            if ((accepted != 0) == still_live) {
                queue->phase = BROKEN;
                return 0;
            }
            if (!accepted)
                return 0;
        }
        queue->pending[queue->cursor++] = 0;
    }
    queue->size = queue->cursor = 0;
    queue->phase = RENDER_READY;
    return 1;
}

int cup_u_destroy_ready_to_render(const CupDestroyQueue *queue)
{
    return same_generation(queue) && !queue->busy && queue->phase == RENDER_READY;
}

static CupDestroyQueue *active_queue;
static uint32_t active_generation;

int cup_u_bind_active_destroy_queue(CupDestroyQueue *queue)
{
    if (active_queue && active_queue->busy)
        return 0;

    int current = active_queue && active_generation == cup_rt_generation()
        && same_generation(active_queue);
    if (current && queue == active_queue)
        return active_queue->phase == INITIAL || active_queue->phase == UPDATING
            || active_queue->phase == RENDER_READY;
    if (current && (active_queue->size || active_queue->phase == UPDATING
                    || active_queue->phase == DRAINING || active_queue->phase == BROKEN))
        return 0;

    if (queue && (!same_generation(queue) || queue->busy || !queue->schedule
                  || !queue->lifecycle || queue->size || queue->cursor
                  || (queue->phase != INITIAL && queue->phase != RENDER_READY)))
        return 0;
    active_queue = queue;
    active_generation = queue ? queue->generation : 0;
    return 1;
}

int cup_u_schedule_gameobject_destroy_zero_delay(unsigned char *owner)
{
    return active_queue && active_generation == cup_rt_generation()
        && same_generation(active_queue)
        && cup_u_request_destroy_gameobject(active_queue, owner);
}
