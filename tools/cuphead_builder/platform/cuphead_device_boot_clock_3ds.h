#ifndef CUPHEAD_DEVICE_BOOT_CLOCK_3DS_H
#define CUPHEAD_DEVICE_BOOT_CLOCK_3DS_H

#include "cuphead_original_device_boot.h"
#include "cuphead_boot_time_policy.h"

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

typedef struct CupDeviceOpeningClock3ds {
    const struct CupDeviceOpeningClock3ds *owner;
    const CupOriginalDeviceBoot *boot;
    CupOriginalDeviceBootServices *services;
    CupBootTimePolicy policy;
    CupDeviceBootClock3ds clock;
} CupDeviceOpeningClock3ds;

/* Install the original TimeManager policy and hardware clock as one
 * owner. The provider supplies live effective settings; no default or
 * prerecorded values. Mount before boot open; release after frame drain. */
int cup_device_opening_clock_3ds_mount(CupDeviceOpeningClock3ds *,const CupOriginalDeviceBoot *,
    CupOriginalDeviceBootServices *,uint32_t,CupBootTimeReadEffective,void *);
int cup_device_opening_clock_3ds_unmount(CupDeviceOpeningClock3ds *);

#endif
