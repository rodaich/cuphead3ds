#ifndef CUPHEAD_HID_3DS_H
#define CUPHEAD_HID_3DS_H
#include <stdint.h>

typedef struct {
    uint32_t generation,frame,held,down,up;
    int16_t circle_x,circle_y;
} Cup3dsHidSample;

typedef struct Cup3dsHidSession {
    const struct Cup3dsHidSession *owner;
    uint32_t generation;
    uint8_t has_frame;
    Cup3dsHidSample sample;
} Cup3dsHidSession;

/* The platform main loop reserves HID scans while this session is open.
 * The session retains its own SDK service reference. The same frame always
 * returns the same sample without advancing the SDK's edge state. */
int cup_3ds_hid_open(Cup3dsHidSession *,uint32_t generation);
int cup_3ds_hid_poll(Cup3dsHidSession *,uint32_t frame,Cup3dsHidSample *);
int cup_3ds_hid_close(Cup3dsHidSession *);
/* One native sample is not a Rewired mapping, analog response, or fixed-tick
 * input receipt. Those are separate original-port compatibility contracts. */
#endif
