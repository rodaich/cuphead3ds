#include "ctr_frame_timeline.h"

bool ctr_timeline_init(CtrTimeline *timeline,const CtrTimelineFrame *frames,size_t count,bool loop)
{
    if (!timeline || !frames || !count || count>CTR_TIMELINE_MAX_FRAMES) return false;
    uint32_t end=0;
    for (size_t i=0;i<count;++i) {
        if (frames[i].end_tick<=end) return false;
        end=frames[i].end_tick;
    }
    *timeline=(CtrTimeline){frames,count,end,0,loop,false};
    return true;
}
static bool valid(const CtrTimeline *timeline)
{
    return timeline && timeline->frames && timeline->count &&
        timeline->count<=CTR_TIMELINE_MAX_FRAMES && timeline->duration &&
        timeline->frames[timeline->count-1].end_tick==timeline->duration &&
        (timeline->finished ? !timeline->loop && timeline->cursor==timeline->duration :
                              timeline->cursor<timeline->duration);
}
bool ctr_timeline_sample(const CtrTimeline *timeline,CtrTimelineSample *out)
{
    if (!valid(timeline) || !out) return false;
    size_t lo=0,hi=timeline->count;
    if (timeline->finished) lo=hi-1;
    else while (lo<hi) {
        const size_t mid=lo+(hi-lo)/2;
        if (timeline->cursor<timeline->frames[mid].end_tick) hi=mid;
        else lo=mid+1;
    }
    if (lo>=timeline->count) return false;
    *out=(CtrTimelineSample){lo,timeline->frames[lo].value,timeline->cursor,timeline->finished};
    return true;
}
bool ctr_timeline_advance(CtrTimeline *timeline,uint64_t delta,CtrTimelineSample *out)
{
    if (!valid(timeline) || !out) return false;
    CtrTimeline next=*timeline;
    if (next.loop) {
        /* Reduce before addition; even UINT64_MAX cannot overflow. */
        next.cursor=(uint32_t)(((uint64_t)next.cursor+delta%next.duration)%next.duration);
    } else if (delta>=(uint64_t)(next.duration-next.cursor)) {
        next.cursor=next.duration;
        next.finished=true;
    } else next.cursor+=(uint32_t)delta;
    if (!ctr_timeline_sample(&next,out)) return false;
    *timeline=next;
    return true;
}
