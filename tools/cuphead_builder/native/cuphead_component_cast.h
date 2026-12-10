#ifndef CUPHEAD_COMPONENT_CAST_H
#define CUPHEAD_COMPONENT_CAST_H

#include <stdint.h>

/* Match managed type, not Unity Object equality. Same-generation destroyed
 * components still have their managed type. Failed nonnull cast leaves out
 * untouched and requires the caller's failure path; never substitutes null. */
int cup_u_checked_component_cast(unsigned char *source, int (*accept)(uint32_t), unsigned char **out);

#endif
