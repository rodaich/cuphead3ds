#include "ctr_fixed_step2d.h"

bool ctr_fixed_init(CtrFixedClock *c,uint32_t ticks,uint32_t max_steps)
{
    if (!c || !ticks || !max_steps || max_steps>CTR_FIXED_MAX_STEPS) return false;
    *c=(CtrFixedClock){ticks,max_steps,0};
    return true;
}
bool ctr_fixed_advance(CtrFixedClock *c,uint64_t delta,CtrFixedBatch *out)
{
    if (!c || !out || !c->step_ticks || !c->max_steps || c->max_steps>CTR_FIXED_MAX_STEPS ||
        c->remainder>=c->step_ticks) return false;
    /* Split before adding, preserving UINT64_MAX input without overflow.
     * For step_ticks==1 the carry is necessarily zero. */
    uint64_t steps=delta/c->step_ticks;
    uint64_t fraction=delta%c->step_ticks+(uint64_t)c->remainder;
    if (fraction>=c->step_ticks) {
        fraction-=c->step_ticks;
        ++steps;
    }
    const uint32_t run=steps>c->max_steps?c->max_steps:(uint32_t)steps;
    c->remainder=(uint32_t)fraction;
    *out=(CtrFixedBatch){run,c->remainder,steps-run};
    return true;
}
static bool valid_axis(int32_t p,int32_t v,int32_t lo,int32_t hi)
{ return lo<hi && p>=lo && p<=hi && v!=INT32_MIN; }
static bool axis(int32_t *p,int32_t *v,int32_t lo,int32_t hi)
{
    const int64_t target=(int64_t)*p+*v;
    if ((*v<0 && target<=lo) || (*v>0 && target>=hi)) {
        *p=*v<0?lo:hi;
        *v=-*v;
        return true;
    }
    *p=(int32_t)target;
    return false;
}
bool ctr_body_step(CtrBody2D *b,const CtrBounds2D *bounds,uint32_t *contacts)
{
    if (!b || !bounds || !contacts ||
        !valid_axis(b->x,b->vx,bounds->min_x,bounds->max_x) ||
        !valid_axis(b->y,b->vy,bounds->min_y,bounds->max_y)) return false;
    CtrBody2D next=*b;
    uint32_t mask=0;
    if (axis(&next.x,&next.vx,bounds->min_x,bounds->max_x)) mask|=CTR_HIT_X;
    if (axis(&next.y,&next.vy,bounds->min_y,bounds->max_y)) mask|=CTR_HIT_Y;
    *b=next;
    *contacts=mask;
    return true;
}
