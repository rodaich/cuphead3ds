#ifndef CUPHEAD_FIRST_AWAKE_H
#define CUPHEAD_FIRST_AWAKE_H
#include <stdint.h>

/* Narrow Application.targetFrameRate service for the original first Awake.
 * Records the request; the 3DS host consumes it as a render pacing target,
 * not a guarantee of achieved FPS or a replacement for Unity fixed ticks. */
int cup_u_first_awake_request_frame_rate(uint32_t rate);
int cup_u_first_awake_read_frame_rate(uint32_t *rate);
/* Private specialized original Awake export: resumes only the exact
 * Cuphead.Init(true) call in scene 0. Returns failure instead of proceeding
 * on absence of authenticated resource/scene services. */
int cup_aot_06000d9b(unsigned char *receiver);
#endif
