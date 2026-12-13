#ifndef CUPHEAD_BOOT_FULL_INIT_H
#define CUPHEAD_BOOT_FULL_INIT_H
#include <stdint.h>

typedef struct {
    void *context;
    /* The same authenticated Resources.Load<Cuphead> / Instantiate binding
     * as first Awake. It must execute the real prefab Awake. */
    int (*instantiate_prefab)(void *);
    int (*activate)(void *,unsigned char *,uint32_t);
    int (*player_awake)(void *);
    int (*online_get)(void *,unsigned char **);
    int (*online_init)(void *,unsigned char *);
    int (*plm_get)(void *,unsigned char **);
    int (*plm_init)(void *,unsigned char *);
    int (*player_init)(void *);
} CupBootFullInit;

/* Signature matches CupStartLoaded.init_full when passed this service cell. */
int cup_boot_full_init_original(void *);
#endif
