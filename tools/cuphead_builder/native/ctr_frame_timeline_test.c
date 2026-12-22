#include "ctr_frame_timeline.h"
#include <assert.h>

static void check(CtrTimeline *t,uint64_t dt,size_t frame,uint32_t cursor,bool done)
{
    CtrTimelineSample s;
    assert(ctr_timeline_advance(t,dt,&s));
    assert(s.index==frame && s.value==t->frames[frame].value && s.cursor==cursor && s.finished==done);
}
int main(void)
{
    const CtrTimelineFrame frames[]={{40,0},{110,1},{200,2}};
    const CtrTimelineFrame invalid[]={{40,0},{40,1}};
    CtrTimeline t={0};
    CtrTimelineSample s={0};
    assert(!ctr_timeline_sample(&t,&s));
    assert(!ctr_timeline_init(&t,frames,0,true));
    assert(!ctr_timeline_init(&t,invalid,2,true));
    assert(ctr_timeline_init(&t,frames,3,true));
    check(&t,39,0,39,false);
    check(&t,1,1,40,false);
    check(&t,0,1,40,false);
    check(&t,69,1,109,false);
    check(&t,1,2,110,false);
    check(&t,90,0,0,false);
    check(&t,UINT64_MAX,0,(uint32_t)(UINT64_MAX%200),false);
    assert(ctr_timeline_init(&t,frames,3,false));
    check(&t,199,2,199,false);
    check(&t,1,2,200,true);
    check(&t,UINT64_MAX,2,200,true);
    assert(!ctr_timeline_init(&t,invalid,2,true)); /* leave live state intact */
    check(&t,0,2,200,true);
    /* Variable delta replay: independently compare against total elapsed. */
    assert(ctr_timeline_init(&t,frames,3,true));
    uint64_t elapsed=0;
    uint32_t rng=0x14243;
    for (unsigned i=0;i<10000;++i) {
        rng=rng*1664525u+1013904223u;
        const uint32_t dt=rng%1001u;
        elapsed+=dt;
        const uint32_t phase=(uint32_t)(elapsed%200u);
        const size_t index=phase<40?0:phase<110?1:2;
        check(&t,dt,index,phase,false);
    }
    /* Single frame and maximum legal duration. */
    const CtrTimelineFrame single[]={{UINT32_MAX,77}};
    assert(ctr_timeline_init(&t,single,1,true));
    check(&t,UINT64_MAX,0,(uint32_t)(UINT64_MAX%UINT32_MAX),false);
    assert(!ctr_timeline_advance(&t,1,NULL));
    return 0;
}
