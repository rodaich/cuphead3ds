#ifndef CUPHEAD_START_FX_INITIALIZE_H
#define CUPHEAD_START_FX_INITIALIZE_H
#include "cuphead_first_start_fx.h"

#define CUP_START_FX_ANIMATION_ITERATOR UINT32_C(0x02000e8a)

typedef struct {
    void *context;
    /* Real renderer capability, not a build-default flag. */
    int (*supports_image_effects)(void *,uint32_t *);
    int (*material_truth)(void *,const unsigned char *,uint32_t *);
    int (*destroy_material_immediately)(void *,unsigned char *);
    /* StartCoroutine on this exact owner, invoking genuine animate_cr MoveNext
       synchronously; no completion can be fabricated when it is unavailable. */
    int (*start_animation)(void *,unsigned char *,unsigned char *);
} CupStartFxInitialize;

/* Inherited original callback for the engine's ordered activation event.
 * Does not toggle Behaviour.enabled, choose the event, or schedule Start. */
int cup_start_fx_on_enable_original(unsigned char *);
#define CUP_OPENING_BLUR_GAMMA UINT32_C(0x020003df)
int cup_opening_blur_on_enable_original(unsigned char *);
int cup_opening_blur_set_enabled_original(const CupStartFxInitialize *,unsigned char *,uint32_t);
int cup_start_fx_set_enabled_original(const CupStartFxInitialize *,unsigned char *,uint32_t);
int cup_start_fx_initialize_original(void *,unsigned char *,unsigned char *);
#endif
