#include "cuphead_first_start.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"

enum { FRESH, WAIT, DONE, HANDOFF, FAIL };

static int live(const CupFirstStart *s)
{
    unsigned char *owner=0;
    return s->generation && s->generation==cup_rt_generation() &&
        cup_rt_typeof(s->receiver)==CUP_FIRST_START_RECEIVER &&
        cup_rt_typeof(s->iterator)==CUP_FIRST_START_ITERATOR &&
        cup_u_read_component_gameobject(s->receiver,&owner) && owner==s->owner;
}

static CupFirstStartStep evaluate(CupFirstStart *s,uint32_t frame)
{
    uint32_t more=2;
    unsigned char *current=s->iterator+1; /* distinguish an unwritten Current from a null yield */
    s->frame=frame;
    s->busy=1;
    const int status=s->move(s->context,s->iterator,&more,&current);
    s->busy=0;
    if (status!=1 || more>1 || !live(s) || (more && current && !cup_rt_typeof(current))) {
        s->state=FAIL;
        return CUP_FIRST_START_FAIL;
    }
    if (!more) {
        s->state=DONE;
        return CUP_FIRST_START_DONE;
    }
    if (current) {
        s->yielded=current;
        s->state=HANDOFF;
        return CUP_FIRST_START_HANDOFF;
    }
    s->state=WAIT;
    return CUP_FIRST_START_WAIT;
}

int cup_first_start_ready(const CupFirstStart *s,uint32_t frame,unsigned char *receiver)
{
    unsigned char *owner=0;
    return s && s->state==FRESH && !s->busy && frame &&
        cup_rt_typeof(receiver)==CUP_FIRST_START_RECEIVER &&
        cup_u_read_component_gameobject(receiver,&owner);
}

CupFirstStartStep cup_first_start(CupFirstStart *s,uint32_t frame,unsigned char *receiver,
    unsigned char *iterator,CupFirstStartMove move,void *context)
{
    unsigned char *owner=0;
    if (!move || cup_rt_typeof(iterator)!=CUP_FIRST_START_ITERATOR ||
        !cup_first_start_ready(s,frame,receiver) ||
        !cup_u_read_component_gameobject(receiver,&owner))
        return CUP_FIRST_START_REJECT;
    s->owner=owner;
    s->receiver=receiver;
    s->iterator=iterator;
    s->move=move;
    s->context=context;
    s->generation=cup_rt_generation();
    return evaluate(s,frame);
}

CupFirstStartStep cup_first_start_tick(CupFirstStart *s,uint32_t frame)
{
    if (!s || s->state==FRESH || s->busy || !frame || frame<s->frame)
        return CUP_FIRST_START_REJECT;
    if (s->state==FAIL || !live(s)) {
        s->state=FAIL;
        return CUP_FIRST_START_FAIL;
    }
    if (s->state==HANDOFF) return CUP_FIRST_START_HANDOFF;
    if (s->state==DONE) return CUP_FIRST_START_DONE;
    if (frame==s->frame) return CUP_FIRST_START_WAIT;
    return evaluate(s,frame);
}

CupFirstStartStep cup_first_start_poll_handoff(CupFirstStart *s,uint32_t frame,
                                             CupFirstStartAwaitPoll poll,void *context)
{
    if (!s || !poll || s->state!=HANDOFF || s->busy || !frame || frame<s->frame)
        return CUP_FIRST_START_REJECT;
    if (!live(s) || !cup_rt_typeof(s->yielded)) {
        s->state=FAIL;
        return CUP_FIRST_START_FAIL;
    }
    if (frame==s->frame) return CUP_FIRST_START_HANDOFF;
    uint32_t ready=2;
    const unsigned char *child=s->yielded;
    s->busy=1;
    const int ok=poll(context,frame,child,&ready);
    s->busy=0;
    if (ok!=1 || !live(s) || ready>1 || s->yielded!=child || !cup_rt_typeof(child)) {
        s->state=FAIL;
        return CUP_FIRST_START_FAIL;
    }
    if (!ready) {
        s->frame=frame;
        return CUP_FIRST_START_HANDOFF;
    }
    s->yielded=0;
    return evaluate(s,frame);
}

int cup_first_start_yielded(const CupFirstStart *s,unsigned char **out)
{
    if (!s || !out || s->busy || s->state!=HANDOFF || !live(s) ||
        !cup_rt_typeof(s->yielded)) return 0;
    *out=s->yielded;
    return 1;
}
