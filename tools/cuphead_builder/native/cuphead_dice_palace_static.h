#ifndef CUPHEAD_DICE_PALACE_STATIC_H
#define CUPHEAD_DICE_PALACE_STATIC_H
#include <stdint.h>

/* Use the same managed Int32[] type as the proven PlayerData arrays. */
unsigned char *cup_u_dice_palace_new_hearts(uint32_t count);
int cup_u_dice_palace_publish_hearts(unsigned char *array);
int cup_u_dice_palace_read_hearts(unsigned char **array);

/* Call only at checked original stores, and finish only after the real
 * .cctor returns successfully. A cold read cannot create class state. */
int cup_u_dice_palace_static_store(uint32_t generation, uint32_t site, uint32_t word);
int cup_u_dice_palace_static_finish(uint32_t generation);
/* Deferred original class-init only with authenticated beforefieldinit. */
int cup_u_dice_palace_static_ensure(void (*cctor)(void));
int cup_u_dice_palace_static_read(uint32_t field, uint32_t *word);
#endif
