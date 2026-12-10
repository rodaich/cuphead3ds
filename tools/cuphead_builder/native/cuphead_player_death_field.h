#ifndef CUPHEAD_PLAYER_DEATH_FIELD_H
#define CUPHEAD_PLAYER_DEATH_FIELD_H

#include <stdint.h>

typedef struct {
    uint32_t owner_tag, field_token, delegate_tag, payload_bytes, offset;
} CupPlayerDeathFieldABI;

/* The builder supplies the independently authenticated FieldDef/layout
 * receipt once per arena generation. These are ordinary ARM32 arena bytes,
 * not an overlay of a native atomic type and not an independent sidecar.
 * All calls and arena writes are serialized on the game thread. */
int cup_player_death_bind_field(const CupPlayerDeathFieldABI *abi);
int cup_player_death_field_read(const unsigned char *stats,unsigned char **snapshot);
/* On success returns previous CLR reference even when it did not match.
 * Exact pointer identity is used, never Unity equality or delegate equality.
 * On failure neither the slot nor the caller's output is changed. */
int cup_player_death_field_compare_exchange(unsigned char *stats,unsigned char *desired,
    unsigned char *expected,unsigned char **observed);
int cup_player_death_field_add(unsigned char *stats,unsigned char *handler);
int cup_player_death_field_remove(unsigned char *stats,unsigned char *handler);

#endif
