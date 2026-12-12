#ifndef CUPHEAD_BOOT_NOISE_H
#define CUPHEAD_BOOT_NOISE_H
#include <stdint.h>

typedef struct {
    uint32_t size, noise_offset;
} CupBootNoiseSlot;
typedef int (*CupBootNoiseInstantiate)(void *,unsigned char *prototype,unsigned char **clone);

/* Original noise segment of Cuphead.Awake. Caller must supply the native
 * field layout and exact authored prototype extracted from the same build;
 * instantiate the matching active clone and execute its original callbacks.
 * On SetParent failure the already assigned CLR field remains changed,
 * matching the original statement order. Never reports the whole Awake done. */
int cup_boot_noise_install(uint32_t generation,unsigned char *cuphead,const CupBootNoiseSlot *,
    unsigned char *authored_prototype,CupBootNoiseInstantiate,void *context);
/* Emitted only when the raw field/MethodSpec and serialized source bind. */
int cup_aot_boot_noise_resume(unsigned char *cuphead,unsigned char *prototype,
    CupBootNoiseInstantiate,void *context);
/* Private original hierarchy, component handles in source order. No scene
 * admission, lifecycle, clip or mixer service is implied. */
int cup_boot_noise_materialize_structure(uint32_t,unsigned char **owners,uint32_t owner_count,
    unsigned char **components,uint32_t component_count,unsigned char **curve_packets,uint32_t packet_count);

/* Private linked translation of original AudioNoiseHandler.Awake. */
int cup_aot_boot_noise_awake(unsigned char *);
int cup_aot_boot_noise_read_current(unsigned char **);
#endif
