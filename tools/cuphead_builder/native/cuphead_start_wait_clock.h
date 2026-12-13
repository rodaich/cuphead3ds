#ifndef CUPHEAD_START_WAIT_CLOCK_H
#define CUPHEAD_START_WAIT_CLOCK_H
#include "cuphead_start_loaded.h"

typedef struct {
    const unsigned char *object;
    double remaining;
    uint32_t generation,last_frame;
} CupStartWaitClock;

/* The original boot WaitForSeconds starts at the end of the yield frame.
 * Only later scaled frame deltas count. The caller samples the live Unity
 * compatibility clock; neither VBlank nor a target FPS measures this wait.
 * See Unity 2017.4 Scripting API, WaitForSeconds (scaled time and frame phase). */
int cup_start_wait_clock_begin(CupStartWaitClock *,uint32_t,const unsigned char *);
int cup_start_wait_clock_advance(CupStartWaitClock *,uint32_t,const unsigned char *,
                                     uint32_t delta_bits,uint32_t *ready);
#endif
