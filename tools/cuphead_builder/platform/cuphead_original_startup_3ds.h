#ifndef CUPHEAD_ORIGINAL_STARTUP_3DS_H
#define CUPHEAD_ORIGINAL_STARTUP_3DS_H

#include "cuphead_hid_3ds.h"

enum { CUP_STARTUP_FRAME_ERROR=-1, CUP_STARTUP_FRAME_EXIT=0, CUP_STARTUP_FRAME_CONTINUE=1 };

/* Production provider, from the verified original bootstrap and scene path.
 * open must start the genuine boot scene and bind a live managed arena.
 * tick runs original gameplay/update/audio/render work for the current scene.
 * It receives raw HID once per frame, not a fabricated managed input profile.
 * The loader is pumped separately, after tick, and returns 1 for wait or
 * success; any other result stops the loop before the next frame. */
int cup_original_startup_open(void);
int cup_original_startup_tick(const Cup3dsHidSample *);
int cup_original_loader_step(void);
/* 1 if closed (or never opened), 0 when cleanup must still be retried. */
int cup_original_startup_close(void);
#endif
