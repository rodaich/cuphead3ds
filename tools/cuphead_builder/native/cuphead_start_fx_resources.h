#ifndef CUPHEAD_START_FX_RESOURCES_H
#define CUPHEAD_START_FX_RESOURCES_H
#include "cuphead_start_fx_initialize.h"

/* Exact stock CheckSupport(false) and Material services. Capabilities and
 * ownership must describe the installed live renderer, not desktop guesses. */
typedef struct {
    void *context;
    const CupStartFxInitialize *lifecycle;
    int (*supports_render_texture_format)(void *,uint32_t,uint32_t *);
    int (*graphics_shader_level)(void *,int32_t *);
    int (*supports_compute_shaders)(void *,uint32_t *);
    int (*shader_truth)(void *,const unsigned char *,uint32_t *);
    int (*shader_supported)(void *,const unsigned char *,uint32_t *);
    int (*material_shader)(void *,const unsigned char *,unsigned char **);
    int (*shader_equal)(void *,const unsigned char *,const unsigned char *,uint32_t *);
    int (*material_create)(void *,const unsigned char *,unsigned char **);
    int (*material_hide_flags)(void *,unsigned char *,uint32_t);
} CupStartFxResources;

/* Original CheckResources CIL. 'ready=0' is original unsupported, while a
 * returned 0 means the provider failed and may not authorize a plain Blit. */
int cup_start_fx_check_resources_original(void *,unsigned char *,uint32_t *);
int cup_start_fx_start_original(const CupStartFxResources *,unsigned char *);
/* Uses the distinct original BlurGamma override and shader/material fields. */
int cup_opening_blur_check_resources_original(void *,unsigned char *,uint32_t *);
int cup_opening_blur_start_original(const CupStartFxResources *,unsigned char *);
#endif
