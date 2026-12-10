#ifndef CUPHEAD_PLAYER_MODE_H
#define CUPHEAD_PLAYER_MODE_H

#include <stdint.h>

/* Call from the authoritative managed startup/write path, not independently
   from an authored scene setting. False and not-yet-initialized are distinct.
   The game loop owns these operations on its managed runtime thread. */
int cup_rt_player_multiplayer_write(uint32_t generation, uint32_t value);
int cup_rt_player_multiplayer_read(uint32_t *value);

#endif
