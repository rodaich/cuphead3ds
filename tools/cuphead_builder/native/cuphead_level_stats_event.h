#ifndef CUPHEAD_LEVEL_STATS_EVENT_H
#define CUPHEAD_LEVEL_STATS_EVENT_H

#include "cuphead_damage_event.h"
#include "cuphead_delegate.h"

/* Sidecar for one proved original level-event storage slot. Arena operations
 * must be serialized as in CupDamageEvent. The two slots are distinct native
 * publications; this API does not infer an offset or identify a Level. */
typedef struct {
    CupDamageEvent event;
    uint32_t method;
} CupLevelStatsEvent;

int cup_level_stats_event_init(CupLevelStatsEvent *event,uint32_t method);
int cup_level_stats_event_update(CupLevelStatsEvent *event,unsigned char *target,int add);
int cup_level_stats_event_invoke(const CupLevelStatsEvent *event,CupLevelStatsActionVisit visit,void *context);

#endif
