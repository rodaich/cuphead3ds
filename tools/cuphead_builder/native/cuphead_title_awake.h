#ifndef CUPHEAD_TITLE_AWAKE_H
#define CUPHEAD_TITLE_AWAKE_H
#include "cuphead_boot_full_init.h"
#include <stdint.h>

typedef struct {
    void *context;
    const CupBootFullInit *boot;
    int (*get_version)(void *,unsigned char **); /* Application.version from original player data. */
    int (*debug_log)(void *,unsigned char *);    /* Debug.Log(object), not a no-op acknowledgement. */
    int (*reset_time)(void *);                  /* Original CupheadTime.Reset including layer dispatch. */
    int (*store_in_game)(void *,uint32_t);        /* Original PlayerData static storage. */
    int (*reset_players)(void *);               /* Original PlayerManager.ResetPlayers. */
} CupTitleAwakeServices;

typedef struct CupTitleAwake {
    const struct CupTitleAwake *owner;
    const unsigned char *receiver;
    uint32_t generation,epoch;
    uint8_t finished;
} CupTitleAwake;

/* Private generated title entry. The verified scene loader owns this one-shot
 * cell and supplies its exact authored StartScreen receiver. A partially
 * executed Awake cannot be retried with the same cell. No OnEnable/Start. */
int cup_aot_title_awake(CupTitleAwake *,unsigned char *receiver,const CupTitleAwakeServices *);
#endif
