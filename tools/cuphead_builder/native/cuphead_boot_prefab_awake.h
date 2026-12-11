#ifndef CUPHEAD_BOOT_PREFAB_AWAKE_H
#define CUPHEAD_BOOT_PREFAB_AWAKE_H
#include <stdint.h>
#include "cuphead_boot_noise.h"
#include "cuphead_boot_settings.h"

typedef enum {
    CUP_PREFAB_AWAKE_FAULT=0,
    CUP_PREFAB_AWAKE_DUPLICATE_RETURN=1,
    CUP_PREFAB_AWAKE_CONTINUE=2,
    CUP_PREFAB_AWAKE_COMPLETE=3
} CupBootPrefabAwake;

/* Original prefix up to, but excluding, the noiseHandler clone. CONTINUE
 * must not be accepted as a successful full Awake or resource Instantiate. */
CupBootPrefabAwake cup_aot_boot_prefab_awake_prefix(unsigned char *cuphead);
/* Emitted only with verified original prefix, noise source and settings tail.
 * Return COMPLETE only after all original Awake statements on the first clone.
 * DUPLICATE_RETURN is a handled duplicate, not a completed first clone. */
CupBootPrefabAwake cup_aot_boot_prefab_awake(unsigned char *cuphead,
    unsigned char *noise_prototype,CupBootNoiseInstantiate,void *noise_context,
    CupBootSettingsGetData,void *settings_context);
int cup_u_read_boot_owner_name(const unsigned char *owner,unsigned char **out);
int cup_u_set_boot_owner_name(const unsigned char *owner,const unsigned char *name);

#endif
