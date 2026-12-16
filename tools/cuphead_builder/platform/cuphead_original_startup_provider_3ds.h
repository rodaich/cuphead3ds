#ifndef CUPHEAD_ORIGINAL_STARTUP_PROVIDER_3DS_H
#define CUPHEAD_ORIGINAL_STARTUP_PROVIDER_3DS_H
#include "cuphead_original_device_boot.h"
#include "cuphead_original_startup_3ds.h"
#include "cuphead_startup_platform_owner_3ds.h"

/* Mandatory private SDK provider. Mount the original data, acquire SDK
 * services via the SDK owner and bind a fresh arena; fill the real services
 * table. Release the asset and render-target borrowers before the SDK owner.
 * Do not publish a scene or run Awake: the entry adapter owns exactly one
 * cup_original_device_boot_open call. Retain the resources until release.
 * Release is called once after any prepare attempt, including partial failure,
 * and must safely unwind whatever was acquired. No fixture or weak fallback. */
int cup_original_startup_provider_prepare(CupOriginalDeviceBoot *,CupOriginalDeviceBootServices *);
void cup_original_startup_provider_release(CupOriginalDeviceBoot *,CupOriginalDeviceBootServices *);
#endif
