#ifndef CUPHEAD_SAVE_INDEX_H
#define CUPHEAD_SAVE_INDEX_H
#include <stdint.h>

/* Production binds the same authoritative static storage used by the original
 * PlayerData type initializer and setter. The callback must return unavailable
 * until that initializer has completed, and must not discover/create saves.
 * No shadow index or assumed initialized array is provided here. */
enum cup_u_playerdata_save_slot { CUP_SAVE_RAW_INDEX, CUP_SAVE_KEY_ARRAY_LENGTH };
typedef int (*cup_u_playerdata_static_reader)(void *, enum cup_u_playerdata_save_slot,
                                               uint32_t *);
int cup_u_bind_playerdata_statics(uint32_t, cup_u_playerdata_static_reader, void *);
int cup_u_read_playerdata_static(uint32_t slot, uint32_t *out);
#endif
