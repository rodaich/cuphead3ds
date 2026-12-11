#ifndef CUPHEAD_ORIGINAL_STARTUP_3DS_H
#define CUPHEAD_ORIGINAL_STARTUP_3DS_H

#include "cuphead_hid_3ds.h"

enum { CUP_STARTUP_FRAME_ERROR=-1, CUP_STARTUP_FRAME_EXIT=0, CUP_STARTUP_FRAME_CONTINUE=1 };

/* Production provider, from the verified original bootstrap and scene path.
 * open must start the genuine boot scene and bind a live managed arena.
 * tick owns lifecycle, original scene scheduling, audio and rendering. It
 * receives raw HID once per frame, not a fabricated managed input profile. */
int cup_original_startup_open(void);
int cup_original_startup_tick(const Cup3dsHidSample *);
void cup_original_startup_close(void);
#endif
