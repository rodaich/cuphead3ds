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
