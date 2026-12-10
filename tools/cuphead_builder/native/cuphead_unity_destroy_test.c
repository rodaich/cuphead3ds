#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_destroy.h"
#include "cuphead_unity_objects.h"

#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
static _Alignas(8) unsigned char arena[256], another_arena[256];
static unsigned char *parent, *child, *component;
static CupDestroyQueue queue, other_queue;
static unsigned schedule_calls, lifecycle_calls, refused, lie, bridge_bound;

static int schedule(void *context, unsigned char *owner, uint32_t generation)
{
    if (context != &queue || generation != cup_rt_generation()
        || cup_u_destroy_end_update(&queue) || cup_u_destroy_ready_to_render(&queue)
        || (bridge_bound && cup_u_bind_active_destroy_queue(0))
        || !cup_u_is_registered_gameobject(owner, CUP_NATIVE_GAMEOBJECT))
        return 0;
    ++schedule_calls;
    return !refused;
}

static int lifecycle(void *context, unsigned char *owner, uint32_t generation)
{
    if (context != &queue || owner != parent || generation != cup_rt_generation()
        || cup_u_destroy_begin_update(&queue) || cup_u_request_destroy_gameobject(&queue, owner)
        || cup_u_destroy_ready_to_render(&queue) || cup_u_bind_active_destroy_queue(&other_queue))
        return 0;
    ++lifecycle_calls;
    if (refused)
        return 0;
    if (lie)
        return 1;
    /* Synthetic lifecycle only: real engine adapter must prove parent/child
     * ancestry and perform all Unity callbacks and subsystem effects. */
    return cup_u_finalize_destroy(child) && cup_u_finalize_destroy(parent);
}

static int register_objects(void)
{
    parent = cup_rt_new(CUP_NATIVE_GAMEOBJECT, 4);
    child = cup_rt_new(CUP_NATIVE_GAMEOBJECT, 4);
    component = cup_rt_new(CUP_NATIVE_TRANSFORM, 4);
    return parent && child && component && cup_u_register(parent, parent)
        && cup_u_register(child, child) && cup_u_register(component, parent);
}

int main(void)
{
    CHECK(cup_u_bind_active_destroy_queue(0));
    bridge_bound = 0;
    CHECK(!cup_u_schedule_gameobject_destroy_zero_delay(0));
    CHECK(!cup_u_destroy_queue_init(&queue, schedule, lifecycle, &queue));
    CHECK(cup_rt_bind_arena(arena, sizeof arena) && register_objects());
    CHECK(!cup_u_destroy_queue_init(&queue, schedule, 0, &queue));
    CHECK(cup_u_destroy_queue_init(&queue, schedule, lifecycle, &queue));
    CHECK(!cup_u_destroy_ready_to_render(&queue));
    CHECK(!cup_u_request_destroy_gameobject(&queue, parent));
    CHECK(!cup_u_schedule_gameobject_destroy_zero_delay(parent));
    CHECK(!cup_u_bind_active_destroy_queue(&other_queue));
    CHECK(cup_u_bind_active_destroy_queue(&queue));
    bridge_bound = 1;
    CHECK(cup_u_destroy_queue_init(&other_queue, schedule, lifecycle, &queue));
    CHECK(!cup_u_schedule_gameobject_destroy_zero_delay(parent));
    CHECK(cup_u_destroy_begin_update(&queue));
    CHECK(!cup_u_request_destroy_gameobject(&queue, 0));
    CHECK(!cup_u_request_destroy_gameobject(&queue, component));
    unsigned char *unregistered = cup_rt_new(CUP_NATIVE_GAMEOBJECT, 4);
    CHECK(unregistered && !cup_u_request_destroy_gameobject(&queue, unregistered));
    refused = 1;
    CHECK(!cup_u_schedule_gameobject_destroy_zero_delay(parent) && schedule_calls == 1);
    refused = 0;
    CHECK(cup_u_schedule_gameobject_destroy_zero_delay(parent) && schedule_calls == 2);
    CHECK(cup_u_schedule_gameobject_destroy_zero_delay(parent) && schedule_calls == 2);
    CHECK(cup_u_schedule_gameobject_destroy_zero_delay(child) && schedule_calls == 3);
    CHECK(!cup_u_bind_active_destroy_queue(0));
    CHECK(!cup_u_bind_active_destroy_queue(&other_queue));
    CHECK(cup_u_is_registered_gameobject(parent, CUP_NATIVE_GAMEOBJECT));
    CHECK(cup_u_is_registered_component(component, CUP_NATIVE_TRANSFORM));
    CHECK(!cup_u_destroy_ready_to_render(&queue) && lifecycle_calls == 0);
    refused = 1;
    CHECK(!cup_u_destroy_end_update(&queue) && lifecycle_calls == 1);
    CHECK(!cup_u_destroy_ready_to_render(&queue));
    CHECK(cup_u_is_registered_gameobject(parent, CUP_NATIVE_GAMEOBJECT));
    CHECK(!cup_u_request_destroy_gameobject(&queue, child));
    refused = 0;
    CHECK(cup_u_destroy_end_update(&queue) && lifecycle_calls == 2);
    CHECK(!cup_u_is_registered_gameobject(parent, CUP_NATIVE_GAMEOBJECT));
    CHECK(!cup_u_is_registered_gameobject(child, CUP_NATIVE_GAMEOBJECT));
    CHECK(!cup_u_is_registered_component(component, CUP_NATIVE_TRANSFORM));
    CHECK(cup_u_destroy_ready_to_render(&queue));
    CHECK(cup_u_bind_active_destroy_queue(0));
    bridge_bound = 0;
    CHECK(!cup_u_schedule_gameobject_destroy_zero_delay(parent));
    CHECK(cup_u_destroy_begin_update(&queue) && !cup_u_destroy_ready_to_render(&queue));
    CHECK(!cup_u_request_destroy_gameobject(&queue, parent));
    CHECK(cup_u_destroy_end_update(&queue));

    CHECK(cup_rt_bind_arena(another_arena, sizeof another_arena) && register_objects());
    CHECK(!cup_u_destroy_ready_to_render(&queue) && !cup_u_destroy_begin_update(&queue));
    CHECK(cup_u_destroy_queue_init(&queue, schedule, lifecycle, &queue));
    CHECK(cup_u_destroy_begin_update(&queue) && cup_u_request_destroy_gameobject(&queue, parent));
    lie = 1;
    CHECK(!cup_u_destroy_end_update(&queue) && !cup_u_destroy_ready_to_render(&queue));
    CHECK(!cup_u_destroy_end_update(&queue) && cup_u_is_registered_gameobject(parent, CUP_NATIVE_GAMEOBJECT));

    CHECK(cup_u_destroy_queue_init(&queue, schedule, lifecycle, &queue));
    CHECK(cup_u_destroy_begin_update(&queue) && cup_u_request_destroy_gameobject(&queue, parent));
    unsigned char *stale = parent;
    CHECK(cup_rt_bind_arena(arena, sizeof arena) && register_objects());
    CHECK(!cup_u_destroy_end_update(&queue) && lifecycle_calls == 3);
    CHECK(cup_u_destroy_queue_init(&queue, schedule, lifecycle, &queue));
    CHECK(cup_u_destroy_begin_update(&queue) && !cup_u_request_destroy_gameobject(&queue, stale));
    CHECK(cup_u_destroy_end_update(&queue) && lifecycle_calls == 3);

    /* Even reusing the queue struct cannot revive its old implicit binding. */
    CHECK(cup_u_bind_active_destroy_queue(&queue));
    bridge_bound = 1;
    CHECK(cup_rt_bind_arena(another_arena, sizeof another_arena) && register_objects());
    CHECK(cup_u_destroy_queue_init(&queue, schedule, lifecycle, &queue));
    CHECK(cup_u_destroy_begin_update(&queue));
    CHECK(!cup_u_schedule_gameobject_destroy_zero_delay(parent) && cup_u_is_registered_gameobject(parent, CUP_NATIVE_GAMEOBJECT));
    CHECK(cup_u_destroy_end_update(&queue));
    CHECK(cup_u_bind_active_destroy_queue(&queue));
    bridge_bound = 1;
    lie = 0;
    CHECK(cup_u_destroy_begin_update(&queue) && cup_u_schedule_gameobject_destroy_zero_delay(parent));
    CHECK(cup_u_is_registered_gameobject(parent, CUP_NATIVE_GAMEOBJECT));
    CHECK(cup_u_destroy_end_update(&queue) && !cup_u_is_registered_gameobject(parent, CUP_NATIVE_GAMEOBJECT));
    CHECK(cup_u_bind_active_destroy_queue(0));
    bridge_bound = 0;
    return 0;
}
