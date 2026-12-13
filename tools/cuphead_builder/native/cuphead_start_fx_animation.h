#ifndef CUPHEAD_START_FX_ANIMATION_H
#define CUPHEAD_START_FX_ANIMATION_H
#include "cuphead_start_fx_initialize.h"

typedef struct {
    void *context;
    /* Authoritative Unity-compatible frame clock, exact binary32 bits. */
    int (*delta_time)(void *,uint32_t *);
} CupStartFxAnimation;

int cup_start_fx_animate_move_original(void *,unsigned char *,uint32_t *,unsigned char **);
/* One original scene's scoped animate_cr task. Start advances synchronously
 * once, then the engine advances it at most once per subsequent frame.
 * Neither the engine mode nor the clock/RNG values are synthesized. */
typedef struct CupStartFxAnimationTask {
    const struct CupStartFxAnimationTask *owner;
    CupStartFxAnimation clock;
    CupFirstStartMove move;
    unsigned char *receiver,*iterator;
    uint32_t generation,frame,last_move;
    uint8_t busy,done,failed;
} CupStartFxAnimationTask;

int cup_start_fx_animation_task_bind(CupStartFxAnimationTask *,uint32_t,
                                    const CupStartFxAnimation *,CupFirstStartMove);
int cup_start_fx_animation_task_frame(CupStartFxAnimationTask *,uint32_t);
int cup_start_fx_animation_task_start(void *,unsigned char *,unsigned char *);
int cup_start_fx_animation_task_tick(CupStartFxAnimationTask *);
#endif
