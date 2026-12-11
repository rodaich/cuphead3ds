#ifndef CUPHEAD_BOOT_RESOURCE_H
#define CUPHEAD_BOOT_RESOURCE_H
#include <stdint.h>

/* Trusted original source materializer. Return only after verified authored
 * state, active-scene admission and synchronous original Awake. Both
 * prototype and clone are Cuphead components, not their owning GameObjects. */
typedef int (*CupBootResourceClone)(void *,unsigned char *prototype,unsigned char **clone);

/* Binds only the raw-key/asset pair proved from Cuphead.Init and its original
 * Resources table. The original managed key is interned in this arena. */
int cup_u_bind_boot_resource(uint32_t generation,unsigned char *key,unsigned char *asset,
    CupBootResourceClone clone,void *context);
int cup_u_boot_resource_load(unsigned char *key,unsigned char **asset);
int cup_u_boot_resource_instantiate(unsigned char *asset,unsigned char **clone);
#endif
