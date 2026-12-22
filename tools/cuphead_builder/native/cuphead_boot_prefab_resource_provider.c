#include "cuphead_boot_prefab_resource_provider.h"
#include "cuphead_arena_fresh_internal.h"
#include "cuphead_boot_resource.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"

static struct {
    uint32_t generation, owner_count, component_count;
    unsigned char *prototype;
    CupBootPrefabMaterialize materialize;
    CupBootPrefabAwakeClone awake;
    int (*restore_behaviours)(uint32_t,unsigned char *const *,uint32_t);
    CupBootPrefabResourceServices services;
} bound;

static int instantiate(void *context,unsigned char *prototype,unsigned char **out)
{
    const uint32_t generation=bound.generation, owners_count=bound.owner_count, count=bound.component_count;
    if (context || !out || prototype!=bound.prototype || !generation || generation!=cup_rt_generation())
        return 0;
    unsigned char *owners[owners_count],*components[count];
    uint8_t excluded[count];
    for (uint32_t i=0;i<count;++i)
        ((volatile uint8_t *)excluded)[i]=UINT8_MAX; /* Restore must supply every entry. */
    const uint32_t checkpoint=cup_rt_allocation_checkpoint();
    if (!bound.materialize(generation,owners,owners_count,components,count) ||
        !bound.restore_behaviours(generation,components,count) ||
        !bound.services.restore(bound.services.restore_context,generation,checkpoint,prototype,owners,owners_count,
                                components,count,excluded) ||
        generation!=cup_rt_generation())
        return 0;
    for (uint32_t i=0;i<count;++i)
        if (excluded[i]>1u)
            return 0;
    return bound.awake(generation,checkpoint,owners,owners_count,components,count,excluded,count,
                       &bound.services.awake,out);
}

int cup_u_bind_boot_prefab_source_resource(uint32_t generation,
    const CupBootPrefabResourcePlan *plan,const CupBootPrefabResourceServices *services)
{
    if (!generation || generation!=cup_rt_generation() || generation==bound.generation ||
        !plan || !plan->source || !plan->literal || !plan->literal_length || plan->literal_length>240u ||
        !plan->materialize || !plan->awake || !plan->restore_behaviours || !services || !services->restore ||
        !services->awake.noise_prototype || !services->awake.instantiate_noise || !services->awake.get_settings ||
        !services->awake.dispatch_lifecycle)
        return 0;
    const uint32_t owners_count=plan->source->owner_count, count=plan->source->component_count;
    const uint32_t receiver=plan->source->receiver_component_index;
    if (!owners_count || owners_count>CUP_ARENA_FRESH_LIMIT/2u ||
        count<owners_count || count>CUP_ARENA_FRESH_LIMIT-owners_count || receiver>=count)
        return 0;
    unsigned char *key=cup_rt_intern_string(plan->literal,plan->literal_length);
    unsigned char *owners[owners_count],*components[count];
    /* Load returns an asset Component, never an admitted scene instance.
     * Its only consumer on this closed path is the matching Instantiate. */
    if (!key || !plan->materialize(generation,owners,owners_count,components,count) ||
        !cup_u_bind_boot_resource(generation,key,components[receiver],instantiate,0))
        return 0;
    bound.generation=generation;
    bound.owner_count=owners_count;
    bound.component_count=count;
    bound.prototype=components[receiver];
    bound.materialize=plan->materialize;
    bound.awake=plan->awake;
    bound.restore_behaviours=plan->restore_behaviours;
    bound.services=*services;
    return 1;
}
