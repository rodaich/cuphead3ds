#ifndef CTR_FIXED_STEP2D_H
#define CTR_FIXED_STEP2D_H

#include <stdbool.h>
#include <stdint.h>

/* Generic fixed-step scheduler. Caller chooses the tick unit; a stall is
 * bounded by max_steps and excess whole steps are explicitly reported as
 * dropped. Fractional time survives, including across a pause (delta=0). */
#define CTR_FIXED_MAX_STEPS 1024u
typedef struct { uint32_t step_ticks,max_steps,remainder; } CtrFixedClock;
typedef struct { uint32_t steps,remainder; uint64_t dropped_steps; } CtrFixedBatch;
bool ctr_fixed_init(CtrFixedClock *,uint32_t step_ticks,uint32_t max_steps);
bool ctr_fixed_advance(CtrFixedClock *,uint64_t delta,CtrFixedBatch *);

/* Integer center positions and per-step velocity (caller units).
 * Discrete, elastic bounds: clamp at the first crossed boundary and reverse
 * velocity for the next step. No swept collision, forces or rigidbody solver. */
typedef struct { int32_t x,y,vx,vy; } CtrBody2D;
typedef struct { int32_t min_x,max_x,min_y,max_y; } CtrBounds2D;
enum { CTR_HIT_X=1, CTR_HIT_Y=2 };
bool ctr_body_step(CtrBody2D *,const CtrBounds2D *,uint32_t *contacts);

#endif
