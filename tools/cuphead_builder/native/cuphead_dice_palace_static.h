#ifndef CUPHEAD_DICE_PALACE_STATIC_H
#define CUPHEAD_DICE_PALACE_STATIC_H
#include <stdint.h>

/* Call only at checked original stores, and finish only after the real
 * .cctor returns successfully. A cold read cannot create class state. */
int cup_u_dice_palace_static_store(uint32_t generation, uint32_t site, uint32_t word);
int cup_u_dice_palace_static_finish(uint32_t generation);
int cup_u_dice_palace_static_read(uint32_t field, uint32_t *word);
#endif
