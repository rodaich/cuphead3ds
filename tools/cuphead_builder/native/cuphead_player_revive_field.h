#ifndef CUPHEAD_PLAYER_REVIVE_FIELD_H
#define CUPHEAD_PLAYER_REVIVE_FIELD_H
#include "cuphead_player_revive_delegate.h"

typedef struct {
    uint32_t owner_tag,delegate_tag,payload_bytes,pre_offset,revive_offset;
} CupPlayerReviveFieldABI;

/* One authenticated layout receipt per arena generation. Both reference
 * slots live in the actual ARM32 payload, not an atomic overlay/sidecar.
 * Caller externally serializes the arena and these operations on the game thread. */
int cup_player_revive_bind_field(const CupPlayerReviveFieldABI *abi);
int cup_player_revive_field_read(const unsigned char *effect,uint32_t slot,unsigned char **out);
/* Previous CLR reference is returned even if expected did not win.
 * Failure leaves field and caller output unchanged. */
int cup_player_revive_field_compare_exchange(unsigned char *effect,uint32_t slot,
    unsigned char *desired,unsigned char *expected,unsigned char **observed);
int cup_player_revive_field_add(unsigned char *effect,uint32_t slot,unsigned char *handler);
int cup_player_revive_field_remove(unsigned char *effect,uint32_t slot,unsigned char *handler);
/* Scoped original MAIN stfld null, emitted only after a successful Invoke. */
int cup_player_revive_field_clear_after_dispatch(unsigned char *effect);

/* Complete original conditional dispatch block. Position is evaluated only
 * after the second field read; invoke uses that immutable snapshot.
 * MAIN clears the actual member after successful dispatch, even if a
 * callback changed its subscriptions. PRE is never cleared here. */
typedef int (*CupRevivePositionSource)(unsigned char *effect,CupReviveVector3 *position,void *context);
int cup_player_revive_field_dispatch(unsigned char *effect,uint32_t slot,
    CupRevivePositionSource evaluate_position,void *context);

#endif
