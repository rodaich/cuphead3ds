#ifndef CTR_FRAME_TIMELINE_H
#define CTR_FRAME_TIMELINE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* Generic discrete animation. The caller chooses the tick unit and supplies
 * immutable, strictly increasing exclusive end ticks. No engine-specific
 * interpolation, state machine, assets, or event callbacks are implied. */
#define CTR_TIMELINE_MAX_FRAMES 4096u
typedef struct { uint32_t end_tick, value; } CtrTimelineFrame;
typedef struct {
    const CtrTimelineFrame *frames;
    size_t count;
    uint32_t duration, cursor;
    bool loop, finished;
} CtrTimeline;
typedef struct {
    size_t index;
    uint32_t value, cursor;
    bool finished;
} CtrTimelineSample;

bool ctr_timeline_init(CtrTimeline *,const CtrTimelineFrame *,size_t,bool loop);
bool ctr_timeline_advance(CtrTimeline *,uint64_t delta_ticks,CtrTimelineSample *);
bool ctr_timeline_sample(const CtrTimeline *,CtrTimelineSample *);
#endif
