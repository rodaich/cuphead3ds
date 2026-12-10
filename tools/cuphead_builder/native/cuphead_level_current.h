#ifndef CUPHEAD_LEVEL_CURRENT_H
#define CUPHEAD_LEVEL_CURRENT_H

#include <stdint.h>

/* The managed runtime explicitly enables default CLR static initialization
 * once per arena. This does not run Level.Awake or select the active scene. */
int cup_u_begin_level_current(uint32_t generation);
int cup_u_write_level_current(unsigned char *value, int (*accept_level)(uint32_t));
int cup_u_read_level_current(int (*accept_level)(uint32_t), unsigned char **out);

#endif
