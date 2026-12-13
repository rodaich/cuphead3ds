#ifndef CUPHEAD_START_FX_CACHE_H
#define CUPHEAD_START_FX_CACHE_H
#include "cuphead_first_start_fx.h"

#define CUP_START_FX_TEXTURE UINT32_C(0x02f005a1)
#define CUP_START_FX_ORDER_MAX 4096u

typedef struct {
    const char *cab;
    int64_t path;
    uint32_t width,height,mips;
} CupStartFxTextureId;

typedef struct {
    const CupStartFxTextureId *order;
    uint32_t count;
    const char *bundle_sha256;
} CupStartFxTexturePlan;

extern const CupStartFxTexturePlan cup_original_screen_fx_textures;

typedef struct {
    void *context;
    /* Must materialize the exact texture from the hash-bound original bundle.
       An unrelated managed wrapper, preview art or fabricated payload is invalid. */
    int (*open)(void *,const char *bundle_sha256);
    int (*get)(void *,const CupStartFxTextureId *,unsigned char **);
} CupStartFxTextureInput;

typedef struct {
    const CupStartFxTexturePlan *plan;
    CupStartFxTextureInput input;
    unsigned char *cached;
    uint32_t generation;
    uint8_t busy;
} CupStartFxTextureCache;

int cup_start_fx_bind(CupStartFxTextureCache *,uint32_t,const CupStartFxTexturePlan *,
                      const CupStartFxTextureInput *);
int cup_start_fx_load_retained(void *,const unsigned char *,unsigned char **);
int cup_start_fx_get_cached(void *,const unsigned char *,unsigned char **);
#endif
