#ifndef CUPHEAD_SPAWN_POSITION_H
#define CUPHEAD_SPAWN_POSITION_H

#include <stdint.h>

/* Position write for the verified, plain and unparented Transform of a
 * freshly cloned player. Uses the current authoritative local TRS, preserves
 * rotation/scale and invalidates derived descendant world observations.
 * Output coordinates are raw finite binary32 words. The caller must establish
 * original clone provenance. This changes only the transform registry, not
 * physics bodies, render buffers or Unity lifecycle callbacks. */
int cup_u_set_spawn_root_position(unsigned char *transform, const uint32_t xyz[3]);

#endif
