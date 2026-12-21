#ifndef CUPHEAD_DEVICE_BOOT_CLOCK_3DS_H
#define CUPHEAD_DEVICE_BOOT_CLOCK_3DS_H

#include "cuphead_original_device_boot.h"

/* The provider's live Unity-compatible time service receives measured
 * unscaled seconds (binary32). It owns timeScale/maxDeltaTime and must
 * return the exact same scaled frame delta exposed to managed callbacks.
 * No implicit scale=1, fixed timestep, or fallback frame time. */
typedef int (*CupBootFrameTimePolicy)(void *,uint32_t generation,uint32_t epoch,
    uint32_t frame,uint32_t unscaled_bits,uint32_t *scaled_bits);

typedef struct CupDeviceBootClock3ds {
    const struct CupDeviceBootClock3ds *owner;
    const CupOriginalDeviceBoot *boot;
    CupBootFrameTimePolicy policy;
    void *context;
    uint32_t generation,frame,epoch,scaled;
    uint8_t busy;
} CupDeviceBootClock3ds;

/* Bind on the startup provider's newly created arena, before its only
 * boot open. Install the returned clock in pipeline.boot.clock. */
int cup_device_boot_clock_3ds_bind(CupDeviceBootClock3ds *,
    const CupOriginalDeviceBoot *,uint32_t,CupBootFrameTimePolicy,void *,CupStartFxAnimation *);

#endif
