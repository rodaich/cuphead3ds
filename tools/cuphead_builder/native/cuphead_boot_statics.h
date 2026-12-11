#ifndef CUPHEAD_BOOT_STATICS_H
#define CUPHEAD_BOOT_STATICS_H
#include <stdint.h>

/* Original Cuphead's CLR cell retains identity after Unity destroys its owner.
 * A raw reference read is not Unity's overloaded null comparison. */
int cup_u_boot_read_current(unsigned char **value);
int cup_u_boot_store_current(unsigned char *value);
int cup_u_boot_read_flag(uint32_t field,uint32_t *value);
int cup_u_boot_store_flag(uint32_t original_site,uint32_t value);
#endif
