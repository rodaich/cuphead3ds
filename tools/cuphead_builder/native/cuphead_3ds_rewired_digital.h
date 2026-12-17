#ifndef CUPHEAD_3DS_REWIRED_DIGITAL_H
#define CUPHEAD_3DS_REWIRED_DIGITAL_H
#include "cuphead_hid_3ds.h"
#include "cuphead_rewired_buttons.h"

typedef struct {
    uint32_t action,physical_bit;
} Cup3dsDigitalAction;

/* Private input owner authenticates the complete solo receiver, action IDs
 * and deliberate one-bit assignments before binding. Copies all mapping
 * rows and binds the managed input provider in the same scene generation.
 * A rejected attempt does not publish a mapping. */
int cup_3ds_rewired_digital_bind(uint32_t generation,const CupRewiredButtonProfile *,
    const Cup3dsDigitalAction *,uint32_t count);

/* Solo path for an explicitly chosen, verified one-bit digital mapping.
 * No default button assignments, axis thresholds, analog calibration,
 * toggle/hold policy or second controller are inferred. Consume the
 * exact libctru sampled edges against the immutable bound map only once through the Rewired frame gate. */
int cup_3ds_rewired_digital_step(const Cup3dsHidSample *,const CupRewiredButtonProfile *,
    const Cup3dsDigitalAction *,uint32_t count,CupRewiredButtonFrameBody,void *context);
#endif
