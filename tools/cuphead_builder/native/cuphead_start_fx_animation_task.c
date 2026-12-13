#include "cuphead_start_fx_animation.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"

static int live(const CupStartFxAnimationTask *s)
{
    return s && s->owner==s && !s->busy && !s->failed &&
        s->generation==cup_rt_generation();
}

static uint32_t read_word(const unsigned char *p)
{
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}

int cup_start_fx_animation_task_bind(CupStartFxAnimationTask *s,uint32_t g,
                                    const CupStartFxAnimation *clock,CupFirstStartMove move)
{
    if (!s || s->owner || s->generation || !g || g!=cup_rt_generation() ||
        !clock || !clock->delta_time || !move) return 0;
    s->owner=s;
    s->generation=g;
    s->clock=*clock;
    s->move=move;
    return 1;
}

int cup_start_fx_animation_task_frame(CupStartFxAnimationTask *s,uint32_t frame)
{
    if (!live(s) || !frame || frame<=s->frame ||
        (s->iterator && !s->done && s->last_move!=s->frame)) return 0;
    s->frame=frame;
    return 1;
}

static int evaluate(CupStartFxAnimationTask *s)
{
    unsigned char *owner=0;
    if (!cup_u_read_component_gameobject(s->receiver,&owner) ||
        !cup_rt_matches_payload(s->iterator,CUP_START_FX_ANIMATION_ITERATOR,24u) ||
        read_word(s->iterator+8u)!=(uint32_t)(uintptr_t)s->receiver) {
        s->failed=1;
        return 0;
    }
    uint32_t more=2u;
    unsigned char *current=s->iterator;
    s->busy=1;
    const int accepted=s->move(&s->clock,s->iterator,&more,&current);
    s->busy=0;
    if (!live(s) || accepted!=1 || more>1u || (more && current)) {
        s->failed=1;
        return 0;
    }
    s->last_move=s->frame;
    s->done=(uint8_t)!more;
    return 1;
}

int cup_start_fx_animation_task_start(void *opaque,unsigned char *receiver,unsigned char *iterator)
{
    CupStartFxAnimationTask *s=opaque;
    if (!live(s) || !s->frame || s->receiver || s->iterator ||
        !cup_rt_matches_payload(receiver,CUP_START_FX_COMPONENT,96u) ||
        !cup_rt_matches_payload(iterator,CUP_START_FX_ANIMATION_ITERATOR,24u) ||
        read_word(iterator+8u)!=(uint32_t)(uintptr_t)receiver || read_word(iterator+20u)!=0u)
        return 0;
    s->receiver=receiver;
    s->iterator=iterator;
    return evaluate(s) && !s->done;
}

int cup_start_fx_animation_task_tick(CupStartFxAnimationTask *s)
{
    if (!live(s) || !s->frame) return 0;
    if (!s->iterator || s->done || s->last_move==s->frame) return 1;
    return evaluate(s);
}
