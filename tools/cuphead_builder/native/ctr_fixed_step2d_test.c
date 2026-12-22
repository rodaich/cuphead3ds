#include "ctr_fixed_step2d.h"
#include <assert.h>

int main(void)
{
    CtrFixedClock clock={0};
    CtrFixedBatch batch={0};
    assert(!ctr_fixed_advance(&clock,1,&batch));
    assert(!ctr_fixed_init(&clock,0,4));
    assert(ctr_fixed_init(&clock,20,4));
    assert(ctr_fixed_advance(&clock,19,&batch) && batch.steps==0 && batch.remainder==19);
    assert(ctr_fixed_advance(&clock,1,&batch) && batch.steps==1 && batch.remainder==0);
    assert(ctr_fixed_advance(&clock,207,&batch) && batch.steps==4 && batch.dropped_steps==6 && batch.remainder==7);
    assert(ctr_fixed_advance(&clock,0,&batch) && batch.steps==0 && batch.remainder==7);
    assert(ctr_fixed_init(&clock,1,4));
    assert(ctr_fixed_advance(&clock,UINT64_MAX,&batch) && batch.steps==4 &&
        batch.dropped_steps==UINT64_MAX-4 && batch.remainder==0);
    assert(ctr_fixed_init(&clock,20,100));
    uint64_t elapsed=0,executed=0;
    uint32_t rng=71;
    for (unsigned i=0;i<10000;++i) {
        rng=rng*1664525u+1013904223u;
        uint32_t delta=rng%1501u;
        elapsed+=delta;
        assert(ctr_fixed_advance(&clock,delta,&batch) && batch.dropped_steps==0);
        executed+=batch.steps;
        assert(executed==elapsed/20 && batch.remainder==elapsed%20);
    }
    const CtrBounds2D bounds={110,170,75,125};
    CtrBody2D body={110,75,10,5};
    uint32_t contact=0;
    for (unsigned i=1;i<=120;++i) {
        assert(ctr_body_step(&body,&bounds,&contact));
        unsigned x=i%12,y=i%20;
        assert(body.x==110+10*(int32_t)(x<=6?x:12-x));
        assert(body.y==75+5*(int32_t)(y<=10?y:20-y));
        assert(contact==((i%6==0?CTR_HIT_X:0)|(i%10==0?CTR_HIT_Y:0)));
    }
    body=(CtrBody2D){160,120,INT32_MAX,INT32_MAX};
    assert(ctr_body_step(&body,&bounds,&contact) && body.x==170 && body.y==125 &&
           contact==(CTR_HIT_X|CTR_HIT_Y));
    body.vy=INT32_MIN;
    assert(!ctr_body_step(&body,&bounds,&contact) && body.x==170 && body.y==125);
    return 0;
}
