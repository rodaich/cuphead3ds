#include "cuphead_boot_prefab_lifecycle.h"
#include "cuphead_boot_renderer_setup.h"
#include "cuphead_object_arena.h"
#include "cuphead_scene_membership.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_create.h"

#define CUP_BOOT_AWAKE_COMPONENT_LIMIT 256u
#define CUP_BOOT_CUPHEAD_TYPE UINT32_C(0x020003ed)
static uint8_t running;

static int live(uint32_t generation,const unsigned char *p,uint32_t tag)
{
    unsigned char *owner=0;
    if (cup_rt_typeof(p)!=tag || !cup_u_read_component_gameobject(p,&owner)) return 0;
    const unsigned char *transform=cup_u_get_transform(owner,CUP_NATIVE_TRANSFORM);
    uint32_t active=0;
    /* Unity's Awake is eligible on an active owner even if Behaviour.enabled
       is false. OnEnable requires a distinct, later eligibility check. */
    return transform && cup_u_scene_contains_live(generation,p,tag,transform) &&
        cup_u_read_transform_owner_active_in_hierarchy(transform,CUP_NATIVE_TRANSFORM,&active) && active==1u;
}

static int run_activation(uint32_t generation,unsigned char *cuphead,
    unsigned char *renderer,unsigned char *const *components,uint32_t component_count,
    const CupBootOrderedAwakePlan *plan,const CupBootOrderedAwakeServices *services,
    const uint8_t *events,CupBootInvokeLifecycle on_enable,
    CupBootCloneInvokeCuphead invoke_cuphead,void *ticket)
{
    if (running || !generation || generation!=cup_rt_generation() ||
        !cuphead || !renderer || !components || !component_count ||
        component_count>CUP_BOOT_AWAKE_COMPONENT_LIMIT ||
        !plan || !plan->rows || !plan->count || plan->count>(events ? component_count*2u : component_count) ||
        plan->count>CUP_BOOT_AWAKE_COMPONENT_LIMIT ||
        !services || !services->invoke_component || !invoke_cuphead || !ticket)
        return 0;
    const uint32_t epoch=cup_u_scene_membership_world_epoch(generation);
    if (!epoch) return 0;
    const uint32_t count=plan->count;
    const CupBootOrderedAwakeServices service=*services;
    CupBootOrderedAwakeRow rows[CUP_BOOT_AWAKE_COMPONENT_LIMIT];
    unsigned char *targets[CUP_BOOT_AWAKE_COMPONENT_LIMIT];
    uint8_t order[CUP_BOOT_AWAKE_COMPONENT_LIMIT];
    unsigned heads=0,renderers=0;
    for (uint32_t i=0;i<count;++i) {
        const CupBootOrderedAwakeRow row=plan->rows[i];
        const uint8_t event=events ? events[i] : CUP_BOOT_LIFECYCLE_AWAKE;
        if (event>CUP_BOOT_LIFECYCLE_ON_ENABLE) return 0;
        if (row.slot>=component_count ||
            row.tag<=0x02000000u || row.tag>=0x02f00000u)
            return 0;
        unsigned char *p=components[row.slot];
        if (!live(generation,p,row.tag) ||
            (row.tag==CUP_BOOT_CUPHEAD_TYPE && p!=cuphead) ||
            (p==cuphead && row.tag!=CUP_BOOT_CUPHEAD_TYPE) ||
            (row.tag==CUP_BOOT_RENDERER && p!=renderer) ||
            (p==renderer && row.tag!=CUP_BOOT_RENDERER))
            return 0;
        uint32_t enabled=0;
        if (event==CUP_BOOT_LIFECYCLE_ON_ENABLE &&
            !cup_u_read_current_behaviour_enabled(p,&enabled)) return 0;
        /* Already walking the prior receivers: check slot duplication in
         * the same pass, without a freestanding memset dependency. */
        for (uint32_t j=0;j<i;++j)
            if (rows[j].slot==row.slot || targets[j]==p) {
                if (rows[j].slot!=row.slot || targets[j]!=p ||
                    order[j]!=CUP_BOOT_LIFECYCLE_AWAKE || event!=CUP_BOOT_LIFECYCLE_ON_ENABLE)
                    return 0;
            }
        rows[i]=row;
        targets[i]=p;
        order[i]=event;
        heads+=(p==cuphead && event==CUP_BOOT_LIFECYCLE_AWAKE);
        renderers+=(p==renderer && event==CUP_BOOT_LIFECYCLE_AWAKE);
    }
    if (heads!=1 || renderers!=1) return 0;

    running=1;
    int ok=1;
    for (uint32_t i=0;i<count && ok;++i) {
        const CupBootOrderedAwakeRow row=rows[i];
        unsigned char *p=targets[i];
        if (generation!=cup_rt_generation() || cup_u_scene_membership_world_epoch(generation)!=epoch ||
            components[row.slot]!=p || !live(generation,p,row.tag)) {
            ok=0;
            break;
        }
        if (order[i]==CUP_BOOT_LIFECYCLE_ON_ENABLE) {
            uint32_t enabled=0;
            ok=cup_u_read_current_behaviour_enabled(p,&enabled) && enabled==1u &&
                on_enable(service.context,p,row.slot,row.tag)==1;
        } else
            ok=(p==cuphead ? invoke_cuphead(ticket,p) :
                service.invoke_component(service.context,p,row.slot,row.tag))==1;
    }
    running=0;
    return ok && generation==cup_rt_generation() && cup_u_scene_membership_world_epoch(generation)==epoch;
}


int cup_boot_prefab_run_ordered_awake(uint32_t generation,unsigned char *cuphead,
    unsigned char *renderer,unsigned char *const *components,uint32_t component_count,
    const CupBootOrderedAwakePlan *plan,const CupBootOrderedAwakeServices *services,
    CupBootCloneInvokeCuphead invoke_cuphead,void *ticket)
{
    return run_activation(generation,cuphead,renderer,components,component_count,plan,services,
        0,0,invoke_cuphead,ticket);
}

int cup_boot_prefab_run_activation(uint32_t generation,unsigned char *cuphead,
    unsigned char *renderer,unsigned char *const *components,uint32_t component_count,
    const CupBootActivationPlan *plan,const CupBootOrderedAwakeServices *services,
    CupBootInvokeLifecycle on_enable,CupBootCloneInvokeCuphead invoke_cuphead,void *ticket)
{
    return plan && plan->events && on_enable &&
        run_activation(generation,cuphead,renderer,components,component_count,plan->receivers,services,
            plan->events,on_enable,invoke_cuphead,ticket);
}
