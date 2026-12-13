#ifndef CUPHEAD_START_FX_RENDER_H
#define CUPHEAD_START_FX_RENDER_H
#include "cuphead_start_fx_initialize.h"

/* Services are the actual render backend and authored shader/material path.
 * They receive exact original managed property strings and float words.
 * CheckResources must execute the original virtual target, including any
 * hardware checks. Passing unsupported merely to skip the FX is invalid. */
typedef struct {
    void *context;
    int (*check_resources)(void *,unsigned char *,uint32_t *);
    int (*blit_plain)(void *,unsigned char *,unsigned char *);
    int (*texture_live)(void *,const unsigned char *,uint32_t *);
    int (*texture_width)(void *,const unsigned char *,uint32_t *);
    int (*texture_height)(void *,const unsigned char *,uint32_t *);
    int (*material_vector)(void *,unsigned char *,const unsigned char *,const uint32_t[4]);
    int (*material_float)(void *,unsigned char *,const unsigned char *,uint32_t);
    int (*material_texture)(void *,unsigned char *,const unsigned char *,unsigned char *);
    int (*settings)(void *,unsigned char **);
    int (*settings_filter)(void *,const unsigned char *,uint32_t *);
    int (*blit_material)(void *,unsigned char *,unsigned char *,unsigned char *,uint32_t);
} CupStartFxRender;

int cup_start_fx_render_original(const CupStartFxRender *,unsigned char *,unsigned char *,unsigned char *);
#endif
