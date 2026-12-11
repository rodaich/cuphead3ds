#ifndef CUPHEAD_BOOT_PREFAB_AWAKE_H
#define CUPHEAD_BOOT_PREFAB_AWAKE_H
#include <stdint.h>

typedef enum {
    CUP_PREFAB_AWAKE_FAULT=0,
    CUP_PREFAB_AWAKE_DUPLICATE_RETURN=1,
    CUP_PREFAB_AWAKE_CONTINUE=2
} CupBootPrefabAwake;

/* Original prefix up to, but excluding, the noiseHandler clone. CONTINUE
 * must not be accepted as a successful full Awake or resource Instantiate. */
CupBootPrefabAwake cup_aot_boot_prefab_awake_prefix(unsigned char *cuphead);
int cup_u_read_boot_owner_name(const unsigned char *owner,unsigned char **out);
int cup_u_set_boot_owner_name(const unsigned char *owner,const unsigned char *name);

#endif
