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

/* The private builder derives this descriptor from the authentic Level
 * fields inherited by VeggiesLevel. Accesses the actual managed words,
 * not the portable sidecar above. All providers for these slots must use
 * the same single-threaded arena; Combine/Remove do not invoke handlers. */
typedef struct CupLevelStatsPayload {
    uint32_t concrete_tag,payload_bytes,win_offset,lose_offset;
} CupLevelStatsPayload;

int cup_level_stats_payload_accept(const CupLevelStatsPayload *layout,uint32_t generation,
    const unsigned char *level);
int cup_level_stats_payload_update(const CupLevelStatsPayload *layout,uint32_t generation,
    unsigned char *level,uint32_t method,unsigned char *target,int add);
/* State-changing leaf for a separately constructed original Action. This
 * preserves the IL order: .ctor precedes callvirt's Level null check. The
 * caller passes the original Level.Current value, not a cached substitute. */
int cup_level_stats_payload_update_action(const CupLevelStatsPayload *layout,uint32_t generation,
    unsigned char *level,uint32_t method,unsigned char *action,int add);
/* Nullable ldfld and non-null callvirt are separate operations. Invoke
 * must use the snapshot from the second original load, not load again. */
int cup_level_stats_payload_read(const CupLevelStatsPayload *layout,uint32_t generation,
    unsigned char *level,uint32_t method,unsigned char **out);
int cup_level_stats_snapshot_invoke(unsigned char *snapshot,uint32_t method,
    CupLevelStatsActionVisit visit,void *context);
int cup_level_stats_payload_invoke(const CupLevelStatsPayload *layout,uint32_t generation,
    unsigned char *level,uint32_t method,CupLevelStatsActionVisit visit,void *context);

/* Leaf for the authenticated original PlayerStatsManager static field. */
int cup_stats_get_global_invincibility(uint32_t *out);
int cup_stats_set_global_invincibility(uint32_t value);

#endif
