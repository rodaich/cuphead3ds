#ifndef CUPHEAD_OPENING_BLUR_STATE_H
#define CUPHEAD_OPENING_BLUR_STATE_H
#include "cuphead_opening_blur_render.h"

typedef struct {
    void *context;
    /* All three belong to this arena and scene. in_game is the authoritative
       PlayerData static; player_data is original get_Data, not a shadow save. */
    int (*settings)(void *,unsigned char **);
    int (*in_game)(void *,uint32_t *);
    int (*player_data)(void *,unsigned char **);
    int (*current)(void *);
} CupOpeningBlurStateOps;

typedef struct {
    CupOpeningBlurStateOps ops;
    uint32_t generation;
    unsigned char *last_settings;
    uint8_t busy;
} CupOpeningBlurState;

int cup_opening_blur_state_bind(CupOpeningBlurState *,const CupOpeningBlurStateOps *);
int cup_opening_blur_state_settings(void *,unsigned char **);
int cup_opening_blur_state_filter(void *,unsigned char *,uint32_t *);
int cup_opening_blur_state_brightness(void *,unsigned char *,uint32_t *);
int cup_opening_blur_state_pow(void *,uint32_t,uint32_t,uint32_t *);
#endif
