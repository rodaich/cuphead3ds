#ifndef CUPHEAD_START_FONT_DISPATCH_H
#define CUPHEAD_START_FONT_DISPATCH_H
#include "cuphead_start_fonts.h"

enum { CUP_START_FONT_LEGACY=1, CUP_START_FONT_TMP=2 };

typedef struct {
    void *context;
    /* Dispatch real original bundle requests and their real typed callbacks.
     * legacy adds the resulting Font into FontCache[k]; TMP dispatch retains
     * the original Object[] order and classifies TMP_FontAsset vs Material.
     * The Coroutine handle must come from the actual request. */
    int (*legacy)(void *,uint32_t,const unsigned char *,const unsigned char *,unsigned char **);
    int (*tmp)(void *,uint32_t,const unsigned char *,unsigned char **);
} CupStartFontLoadService;

int cup_start_font_dispatch_original(void *,unsigned char **);
#endif
