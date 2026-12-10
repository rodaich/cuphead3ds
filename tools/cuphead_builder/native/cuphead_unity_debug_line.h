#ifndef CUPHEAD_UNITY_DEBUG_LINE_H
#define CUPHEAD_UNITY_DEBUG_LINE_H

#include <stdint.h>

typedef struct {
    uint32_t start[3], end[3], rgba[4], duration_bits, depth_test;
} CupDebugLine;

/* Engine-owned synchronous delivery for the original internal call. The sink
 * may copy the record; it must not retain this pointer beyond the call. A
 * sink returning 1 accepts responsibility for rendering or recording it.
 * Single-threaded, bound to the current live arena; a null sink unbinds. */
typedef int (*CupDebugLineSink)(const CupDebugLine *, void *);
int cup_u_bind_debug_line_sink(CupDebugLineSink sink, void *context);

/* Preserve exact Unity vectors, color (r,g,b,a), duration and depth flag,
 * without inventing defaults, discarding requests or claiming visible output. */
int cup_u_debug_draw_line(const uint32_t start[3], const uint32_t end[3],
                           const uint32_t rgba[4], uint32_t duration_bits,
                           uint32_t depth_test);

#endif
