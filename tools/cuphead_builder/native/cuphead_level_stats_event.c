#include "cuphead_level_stats_event.h"
#include "cuphead_object_arena.h"

static int known(uint32_t method)
{
    return method==CUP_LEVEL_STATS_WIN || method==CUP_LEVEL_STATS_LOSE;
}

static int live(const CupLevelStatsEvent *event)
{
    return event && known(event->method) && event->event.slot.tag==CUP_LEVEL_STATS_ACTION_TAG &&
        event->event.slot.generation!=0 && event->event.slot.generation==cup_rt_generation();
}

int cup_level_stats_event_init(CupLevelStatsEvent *event,uint32_t method)
{
    if (!event || !known(method) || !cup_rt_generation() ||
        !cup_damage_event_init(&event->event,CUP_LEVEL_STATS_ACTION_TAG))
        return 0;
    event->method=method;
    return 1;
}

int cup_level_stats_event_update(CupLevelStatsEvent *event,unsigned char *target,int add)
{
    if (!live(event) || (add!=0 && add!=1))
        return 0;
    unsigned char *handler=cup_delegate_bind_level_stats_action(target,event->method);
    return handler && (add?cup_damage_event_add(&event->event,handler):
                           cup_damage_event_remove(&event->event,handler));
}

typedef struct {
    CupLevelStatsActionVisit visit;
    void *context;
    uint32_t method;
} Visit;

static int check_member(unsigned char *target,uint32_t method,void *opaque,int invoke)
{
    Visit *v=opaque;
    return method==v->method && v->visit(target,method,v->context,invoke)==1;
}

int cup_level_stats_event_invoke(const CupLevelStatsEvent *event,CupLevelStatsActionVisit visit,void *context)
{
    CupDelegateRef snapshot,checked;
    if (!live(event) || !visit || !cup_damage_event_read(&event->event,&snapshot) ||
        !cup_delegate_slot_prepare(&event->event.slot,snapshot.reference,&checked))
        return 0;
    Visit v={visit,context,event->method};
    return !checked.reference || cup_delegate_visit_level_stats_action(checked.reference,check_member,&v,1);
}

int cup_level_stats_payload_accept(const CupLevelStatsPayload *layout,uint32_t generation,
                                   const unsigned char *level)
{
    return layout && generation && generation==cup_rt_generation() &&
        layout->concrete_tag==0x020002edu && layout->payload_bytes>=8 &&
        layout->win_offset<=layout->payload_bytes-4 && layout->lose_offset<=layout->payload_bytes-4 &&
        !((layout->win_offset|layout->lose_offset)&3u) && layout->win_offset!=layout->lose_offset &&
        cup_rt_matches_payload(level,layout->concrete_tag,layout->payload_bytes);
}

static unsigned char *managed_slot(const CupLevelStatsPayload *layout,uint32_t generation,
                                   unsigned char *level,uint32_t method)
{
    if (!known(method) || !cup_level_stats_payload_accept(layout,generation,level)) return 0;
    return level+(method==CUP_LEVEL_STATS_WIN?layout->win_offset:layout->lose_offset);
}

static unsigned char *read_action(const unsigned char *slot)
{
    uint32_t word=slot[0]|(uint32_t)slot[1]<<8|(uint32_t)slot[2]<<16|(uint32_t)slot[3]<<24;
    return (unsigned char *)(uintptr_t)word;
}

static int correct_method(unsigned char *target,uint32_t method,void *context,int invoke)
{
    (void)target;
    return !invoke && method==*(const uint32_t *)context;
}

int cup_level_stats_payload_update_action(const CupLevelStatsPayload *layout,uint32_t generation,
    unsigned char *level,uint32_t method,unsigned char *action,int add)
{
    unsigned char *slot=managed_slot(layout,generation,level,method);
    if (!slot || (add!=0 && add!=1) || !action ||
        !cup_delegate_visit_level_stats_action(action,correct_method,&method,0))
        return 0;
    unsigned char *current=read_action(slot);
    if (current && !cup_delegate_visit_level_stats_action(current,correct_method,&method,0))
        return 0;
    unsigned char *next;
    if (!(add?cup_delegate_combine(CUP_LEVEL_STATS_ACTION_TAG,current,action,&next):
              cup_delegate_remove(CUP_LEVEL_STATS_ACTION_TAG,current,action,&next)))
        return 0;
    /* Under exclusive arena access no code can mutate this word between
     * snapshot and store. Validate this invariant rather than use C atomics
     * on unpacked managed byte storage. */
    return generation==cup_rt_generation() && read_action(slot)==current &&
        cup_rt_store_ref(slot,next,CUP_LEVEL_STATS_ACTION_TAG);
}

int cup_level_stats_payload_update(const CupLevelStatsPayload *layout,uint32_t generation,
    unsigned char *level,uint32_t method,unsigned char *target,int add)
{
    if (!managed_slot(layout,generation,level,method) || (add!=0 && add!=1)) return 0;
    unsigned char *action=cup_delegate_bind_level_stats_action(target,method);
    return action && cup_level_stats_payload_update_action(layout,generation,level,method,action,add);
}

int cup_level_stats_payload_read(const CupLevelStatsPayload *layout,uint32_t generation,
    unsigned char *level,uint32_t method,unsigned char **out)
{
    unsigned char *slot=managed_slot(layout,generation,level,method);
    if (!slot || !out) return 0;
    unsigned char *action=read_action(slot);
    if (action && !cup_delegate_visit_level_stats_action(action,correct_method,&method,0))
        return 0;
    *out=action;
    return 1;
}

int cup_level_stats_snapshot_invoke(unsigned char *snapshot,uint32_t method,
    CupLevelStatsActionVisit visit,void *context)
{
    if (!known(method) || !visit || !snapshot) return 0;
    Visit v={visit,context,method};
    return cup_delegate_visit_level_stats_action(snapshot,check_member,&v,1);
}

int cup_level_stats_payload_invoke(const CupLevelStatsPayload *layout,uint32_t generation,
    unsigned char *level,uint32_t method,CupLevelStatsActionVisit visit,void *context)
{
    unsigned char *snapshot;
    return visit && cup_level_stats_payload_read(layout,generation,level,method,&snapshot) &&
        (!snapshot || cup_level_stats_snapshot_invoke(snapshot,method,visit,context));
}

/* One managed Boolean slot, zeroed on first access in each arena. The
 * original type has no .cctor; no callbacks or event subscriptions run here. */
static uint32_t invincibility_generation;
static unsigned char invincibility_value;

static int global_invincibility_slot(void)
{
    uint32_t generation=cup_rt_generation();
    if (!generation) return 0;
    if (generation!=invincibility_generation) {
        invincibility_value=0;
        invincibility_generation=generation;
    }
    return 1;
}

int cup_stats_get_global_invincibility(uint32_t *out)
{
    if (!out || !global_invincibility_slot()) return 0;
    *out=invincibility_value;
    return 1;
}

int cup_stats_set_global_invincibility(uint32_t value)
{
    if (value>1u || !global_invincibility_slot()) return 0;
    invincibility_value=(unsigned char)value;
    return 1;
}
