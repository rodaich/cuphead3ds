#include "cuphead_start_title.h"
#include "cuphead_object_arena.h"

int cup_start_title_coroutine_bind(CupStartTitleCoroutine *s,CupFirstStart *parent,CupFirstStartMove original)
{
    if (!s || s->parent || s->generation || !parent || parent->busy || parent->generation ||
        !cup_rt_generation() || !original) return 0;
    s->parent=parent;
    s->move=original;
    s->generation=cup_rt_generation();
    return 1;
}

static int live(const CupStartTitleCoroutine *s)
{
    return s && s->parent && !s->busy && !s->failed &&
        s->generation==cup_rt_generation() && s->generation==s->parent->generation &&
        s->parent->busy && cup_rt_typeof(s->parent->receiver)==CUP_FIRST_START_RECEIVER;
}

int cup_start_title_coroutine_start(void *opaque,unsigned char *receiver,unsigned char *child,
                                    CupFirstStartMove move,void *context,unsigned char **out)
{
    CupStartTitleCoroutine *s=opaque;
    if (!live(s) || s->handle || s->iterator || s->done || !out ||
        move!=s->move || !context || receiver!=s->parent->receiver ||
        !s->parent->frame || !cup_rt_matches_payload(child,CUP_START_TITLE_ITERATOR,16u)) return 0;
    uint32_t more=2u;
    unsigned char *current=child;
    s->busy=1;
    const int status=move(context,child,&more,&current);
    s->busy=0;
    if (status!=1 || !live(s) || more!=1u || current) {
        s->failed=1;
        return 0;
    }
    unsigned char *handle=cup_rt_new(CUP_START_TITLE_HANDLE,4u);
    if (!handle) {
        s->failed=1;
        return 0;
    }
    s->receiver=receiver;
    s->iterator=child;
    s->handle=handle;
    s->context=context;
    s->frame=s->parent->frame;
    *out=handle;
    return 1;
}

int cup_start_title_coroutine_poll(void *opaque,uint32_t frame,const unsigned char *handle,uint32_t *ready)
{
    CupStartTitleCoroutine *s=opaque;
    if (!live(s) || !ready || !handle || handle!=s->handle || handle!=s->parent->yielded ||
        s->receiver!=s->parent->receiver || cup_rt_typeof(handle)!=CUP_START_TITLE_HANDLE ||
        !cup_rt_matches_payload(s->iterator,CUP_START_TITLE_ITERATOR,16u) ||
        frame<=s->frame || s->done) return 0;
    uint32_t more=2u;
    unsigned char *current=s->iterator;
    s->busy=1;
    const int status=s->move(s->context,s->iterator,&more,&current);
    s->busy=0;
    if (status!=1 || !live(s) || more>1u || (more && current)) {
        s->failed=1;
        return 0;
    }
    s->frame=frame;
    s->done=(uint8_t)!more;
    *ready=s->done;
    return 1;
}
