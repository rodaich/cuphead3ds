#ifndef CUPHEAD_START_PRELOAD_H
#define CUPHEAD_START_PRELOAD_H
#include "cuphead_start_fonts.h"

#define CUP_START_PRELOAD_NAMES UINT32_C(0x02dffffa)
#define CUP_START_ASSET_OPTION UINT32_C(0x020003a7)
#define CUP_START_ASYNC_OPERATION UINT32_C(0x02f00013)

typedef struct {
    void *context;
    /* Exact original DLCManager.LoadPersistentAssets and scoped closed
       AssetLoader<T> methods. A null DLC result is distinct from empty. */
    int (*dlc_load)(void *,unsigned char **);
    int (*preload_names)(void *,uint32_t,const unsigned char *,unsigned char **);
    int (*load_asset)(void *,uint32_t,const unsigned char *,unsigned char *,unsigned char **);
    /* Exact integer overload SceneManager.LoadSceneAsync(index, Single).
       Return the genuine admitted engine operation. */
    int (*load_scene_async)(void *,uint32_t,uint32_t,unsigned char **);
} CupStartPreload;

int cup_start_preload_move_parent(void *,unsigned char *,uint32_t *,unsigned char **);
#endif
