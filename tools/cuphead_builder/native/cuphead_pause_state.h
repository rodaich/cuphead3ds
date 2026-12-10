#ifndef CUPHEAD_PAUSE_STATE_H
#define CUPHEAD_PAUSE_STATE_H
#include <stdint.h>

/* Called by the CLR static initializer dispatcher only after the actual
 * PauseManager .cctor has successfully installed its authored children list.
 * An arena reset alone does not initialize this live state. */
int cup_u_pause_state_publish_initialized(uint32_t arena_generation);
int cup_u_pause_state_read(uint32_t *state);
/* Exact PauseManager.Reset, Pause and Unpause write sites only. This action
 * does not perform any of the remaining audio, clock, or event side effects. */
int cup_u_pause_state_write(uint32_t original_site,uint32_t state);
#endif
