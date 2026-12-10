#ifndef CUPHEAD_PLAYER_DEATH_DELEGATE_H
#define CUPHEAD_PLAYER_DEATH_DELEGATE_H

#include "cuphead_damage_event.h"
#include "cuphead_delegate.h"

/* void OnDeath(PlayerId), with the signed enum carried as exact I4 bits. */
typedef void (*CupPlayerDeathThunk)(unsigned char *receiver,uint32_t player_id_bits);
typedef struct {
    uint32_t receiver_tag, method;
    CupPlayerDeathThunk thunk;
} CupPlayerDeathTarget;
typedef struct {
    unsigned char *receiver;
    uint32_t generation, method;
} CupPlayerDeathBinding;

/* Single-threaded exclusive enrollment per arena generation. The compiler
 * supplies exactly three proved receiver/MethodDef pairs and canonical
 * typed thunks from the original virtual slot; no inferred fallback. */
int cup_player_death_bind_targets(const CupPlayerDeathTarget *targets,uint32_t count);
int cup_player_death_resolve(unsigned char *receiver,CupPlayerDeathBinding *out);
unsigned char *cup_player_death_delegate_new(unsigned char *receiver,const CupPlayerDeathBinding *binding);
int cup_player_death_delegate_validate(unsigned char *snapshot);
int cup_player_death_delegate_invoke(unsigned char *snapshot,uint32_t player_id_bits);

/* Own the sidecar at a stable address. Only the bound original event user
 * may add/remove/raise after resolving the actual PlayerStatsManager owner.
 * No wiring to that original field or its allocation is implied here. */
typedef struct {
    CupDamageEvent event;
} CupPlayerDeathEvent;
int cup_player_death_event_init(CupPlayerDeathEvent *event);
int cup_player_death_event_add(CupPlayerDeathEvent *event,unsigned char *handler);
int cup_player_death_event_remove(CupPlayerDeathEvent *event,unsigned char *handler);
int cup_player_death_event_invoke(const CupPlayerDeathEvent *event,uint32_t player_id_bits);

#endif
