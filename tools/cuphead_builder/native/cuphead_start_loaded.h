#ifndef CUPHEAD_START_LOADED_H
#define CUPHEAD_START_LOADED_H
#include "cuphead_first_start.h"

#define CUP_START_WAIT_FOR_SECONDS UINT32_C(0x02f00015)

typedef struct {
    void *context;
    /* Exact original live AssetBundleLoader and closed AssetLoader<T> state,
       not a counter standing in for unloaded engine resources. */
    int (*load_counter)(void *,uint32_t *);
    int (*persistent_loaded)(void *,uint32_t,uint32_t *);
    int (*init_full)(void *); /* Actual original Cuphead.Init(false). */
    int (*refresh_dlc)(void *); /* Actual original DLCManager.RefreshDLC. */
    CupFirstStartContinuation later; /* PC12 onwards, actual DLC and SceneLoader. */
} CupStartLoaded;

int cup_start_loaded_move_parent(void *,unsigned char *,uint32_t *,unsigned char **);
/* Engine awaits this exact object using scaled time and Unity's frame phase,
 * not a wall-clock timer started while the original dispatch was running. */
int cup_start_wait_for_seconds_bits(const unsigned char *,uint32_t *);
#endif
