#ifndef CUPHEAD_FIRST_START_FX_H
#define CUPHEAD_FIRST_START_FX_H
#include "cuphead_first_start.h"

#define CUP_START_FX_COMPONENT UINT32_C(0x020003e2)
#define CUP_START_FX_TEXTURES UINT32_C(0x02d005a1)

/* The same authenticated provider supplies the actual retained Texture2D[]
 * and cached texture identity in the same engine encounter order.
 * find and initialize are the original typed query and compiled managed call,
 * not fallbacks to no effects. Unavailable services must return failure. */
typedef struct {
    void *context;
    int (*load_retained)(void *,const unsigned char *,unsigned char **);
    int (*find)(void *,unsigned char **);
    int (*get_cached)(void *,const unsigned char *,unsigned char **);
    int (*initialize)(void *,unsigned char *,unsigned char *);
    CupFirstStartContinuation later; /* actual original MoveNext, PC >= 4 */
} CupFirstStartFx;

int cup_start_fx_find_original(void *,unsigned char **);
int cup_first_start_move_screen_fx(void *,unsigned char *,uint32_t *,unsigned char **);
#endif
