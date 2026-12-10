#include "cuphead_player_prefab_provider.h"
#include "cuphead_player_instantiate.h"
#include "cuphead_object_arena.h"
#include "cuphead_arena_fresh_internal.h"

static CupPlayerPrefabServices services;
static void *engine_context;
static uint32_t services_generation;
static int poisoned, busy;

static int clone_player(void *context, unsigned char *prototype, uint32_t actor_type,
                        uint32_t generation, CupPlayerCloneResult *result)
{
    const CupPlayerPrefabPlan *plan = 0;
    if (!result || context != &services || busy || poisoned || !generation ||
        generation != services_generation || generation != cup_rt_generation())
        return 0;
    busy = 1;
    const uint32_t checkpoint = cup_rt_allocation_checkpoint();
    if (services.preflight(engine_context,prototype,actor_type,generation,&plan) != 1 ||
        generation != cup_rt_generation() ||
        checkpoint != cup_rt_allocation_checkpoint()) {
        /* A contract violation may have already created side effects. */
        poisoned = generation != cup_rt_generation() ||
                   checkpoint != cup_rt_allocation_checkpoint();
        goto fail;
    }
    if (!plan || !plan->owners || !plan->components || !plan->owner_count ||
        plan->owner_count > CUP_ARENA_FRESH_LIMIT/2 || plan->component_count < plan->owner_count ||
        plan->component_count > CUP_ARENA_FRESH_LIMIT - plan->owner_count ||
        plan->actor_component_index >= plan->component_count)
        goto fail;
    const uint32_t actor_index = plan->actor_component_index;
    if (plan->owners[0].parent_owner_index != UINT32_MAX ||
        plan->components[actor_index].owner_index != 0 ||
        plan->components[actor_index].exact_native_tag != actor_type)
        goto fail;
    for (uint32_t i=0;i<plan->component_count;++i)
        if (i != actor_index && plan->components[i].exact_native_tag == actor_type)
            goto fail;
    for (uint32_t i=1;i<plan->owner_count;++i)
        if (plan->owners[i].parent_owner_index >= i)
            goto fail;
    {
        unsigned char *owner_handles[plan->owner_count], *component_handles[plan->component_count];
        if (!cup_u_materialize_prefab_with_authored_state(generation,
                plan->owners,plan->owner_count,plan->components,plan->component_count,
                plan->slots,plan->slot_count,plan->fixups,plan->fixup_count,
                plan->scalars,plan->scalar_count,plan->writes,plan->write_count,
                owner_handles,component_handles))
            goto fail;
        /* Past allocation/Unity-object registration the operation cannot
           be retried. Runtime errors are fatal to this startup generation. */
        CupPlayerPrefabInstance instance = {generation,plan,owner_handles,component_handles};
        unsigned char *actor = component_handles[actor_index];
        poisoned = 1;
        if (services.restore_authored_state(engine_context,&instance) != 1 ||
            generation != cup_rt_generation() ||
            services.admit_scene(engine_context,&instance) != 1 ||
            generation != cup_rt_generation() ||
            services.run_original_lifecycle(engine_context,&instance) != 1 ||
            generation != cup_rt_generation() ||
            !cup_u_is_registered_component(actor,actor_type))
            goto fail;
        *result = (CupPlayerCloneResult){actor,generation,CUP_PLAYER_CLONE_COMPLETE};
        poisoned = 0;
        busy = 0;
        return 1;
    }
fail:
    busy = 0;
    return 0;
}

int cup_u_bind_player_prefab_services(uint32_t generation,
                                      const CupPlayerPrefabServices *incoming, void *context)
{
    if (busy || !incoming || !incoming->preflight || !incoming->restore_authored_state ||
        !incoming->admit_scene || !incoming->run_original_lifecycle ||
        !cup_u_bind_player_instantiate(generation,clone_player,&services))
        return 0;
    services = *incoming;
    engine_context = context;
    services_generation = generation;
    poisoned = 0;
    return 1;
}
