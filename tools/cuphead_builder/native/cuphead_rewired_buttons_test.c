#include "cuphead_rewired_buttons.h"
#include "cuphead_object_arena.h"

static _Alignas(8) unsigned char arena[512], newer[512];
static unsigned char *first,*second,*unbound,*other;
static uint32_t gen, calls, failure;
static uint32_t actions0[]={2u,7u,UINT32_MAX}, actions1[]={2u};
static CupRewiredButtonValue words0[]={{2,0,1,1},{7,1,0,0},{UINT32_MAX,0,0,1}};
static CupRewiredButtonValue words1[]={{2,1,1,0}};
static CupRewiredButtonSnapshot snapshots[2];
static CupRewiredButtonProfile profiles[2];

#define CHECK(c) do { if (!(c)) return __LINE__; } while (0)
#define EFFECT(c) do { if (!(c)) {failure=__LINE__; return 0;} } while (0)

static int expect(const unsigned char *who,uint32_t action,uint32_t query,uint32_t want)
{
    uint32_t out=99;
    return cup_rt_rewired_get_button(who,action,query,&out) && out==want;
}

static int good(void *context,uint32_t frame)
{
    EFFECT(context==&calls && frame==10u);
    ++calls;
    EFFECT(expect(first,2,0,0) && expect(first,2,1,1) && expect(first,2,2,1));
    EFFECT(expect(first,7,0,1) && expect(first,7,1,0) && expect(first,7,2,0));
    EFFECT(expect(first,UINT32_MAX,2,1));
    EFFECT(expect(second,2,0,1) && expect(second,2,1,1) && expect(second,2,2,0));
    words0[0].held=1;
    words0[0].down=0;
    actions0[0]=3;
    EFFECT(expect(first,2,0,0) && expect(first,2,1,1));
    words0[0].held=0;
    words0[0].down=1;
    return 1;
}

static int should_not_run(void *context,uint32_t frame)
{
    (void)context;
    (void)frame;
    ++calls;
    failure=999;
    return 1;
}

static int rejects_unknown(void *context,uint32_t frame)
{
    (void)context;
    uint32_t out=99;
    ++calls;
    const unsigned char *who=frame==12u ? unbound : frame==13u ? other : first;
    uint32_t action=frame==11u ? 8u : 2u;
    uint32_t query=frame==14u ? 3u : 0u;
    EFFECT(!cup_rt_rewired_get_button(who,action,query,&out) && out==99);
    EFFECT(!cup_rt_rewired_get_button(first,2,0,&out) && out==99);
    return 1; /* Provider must surface the fault even if the callback doesn't. */
}

static int rejects_reentry(void *context,uint32_t frame)
{
    (void)context;
    ++calls;
    EFFECT(!cup_rewired_buttons_step(gen,frame,snapshots,2,should_not_run,0));
    EFFECT(!cup_rewired_buttons_bind(gen,profiles,2));
    return 1;
}

static int retires(void *context,uint32_t frame)
{
    (void)context;
    (void)frame;
    uint32_t out=99;
    ++calls;
    EFFECT(cup_rt_bind_arena(newer,sizeof newer));
    EFFECT(!cup_rt_rewired_get_button(first,2,0,&out) && out==99);
    return 1;
}

static int reborn(void *context,uint32_t frame)
{
    (void)context;
    ++calls;
    EFFECT(frame==0 && expect(first,2,2,1));
    return 1;
}

int main(void)
{
    uint32_t out=99;
    CHECK(!cup_rt_rewired_get_button(0,2,0,&out) && out==99);
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    gen=cup_rt_generation();
    first=cup_rt_new(CUP_REWIRED_PLAYER_TAG,4);
    second=cup_rt_new(CUP_REWIRED_PLAYER_TAG,4);
    unbound=cup_rt_new(CUP_REWIRED_PLAYER_TAG,4);
    other=cup_rt_new(0x02000042u,4);
    CHECK(first && second && unbound && other);
    profiles[0]=(CupRewiredButtonProfile){first,actions0,3};
    profiles[1]=(CupRewiredButtonProfile){first,actions1,1};
    CHECK(!cup_rewired_buttons_bind(gen,profiles,2)); /* duplicate receiver */
    profiles[1].receiver=other;
    CHECK(!cup_rewired_buttons_bind(gen,profiles,2)); /* wrong TypeRef shadow */
    profiles[1].receiver=second;
    actions0[1]=2;
    CHECK(!cup_rewired_buttons_bind(gen,profiles,2)); /* duplicate action */
    actions0[1]=7;
    CHECK(!cup_rewired_buttons_bind(gen+1,profiles,2));
    CHECK(cup_rewired_buttons_bind(gen,profiles,2));
    CHECK(!cup_rewired_buttons_bind(gen,profiles,2));
    CHECK(!cup_rt_rewired_get_button(first,2,0,&out) && out==99);
    snapshots[0]=(CupRewiredButtonSnapshot){first,words0,3};
    snapshots[1]=(CupRewiredButtonSnapshot){second,words1,1};
    CHECK(!cup_rewired_buttons_step(gen,10,snapshots,1,should_not_run,0));
    snapshots[1].receiver=first;
    CHECK(!cup_rewired_buttons_step(gen,10,snapshots,2,should_not_run,0));
    snapshots[1].receiver=second;
    words1[0].down=2;
    CHECK(!cup_rewired_buttons_step(gen,10,snapshots,2,should_not_run,0));
    words1[0].down=1;
    words0[1].action=8;
    CHECK(!cup_rewired_buttons_step(gen,10,snapshots,2,should_not_run,0));
    words0[1].action=7;
    CHECK(!calls && !failure);
    CHECK(cup_rewired_buttons_step(gen,10,snapshots,2,good,&calls) && calls==1 && !failure);
    CHECK(!cup_rewired_buttons_step(gen,10,snapshots,2,should_not_run,0));
    CHECK(!cup_rewired_buttons_step(gen,9,snapshots,2,should_not_run,0));
    CHECK(!cup_rt_rewired_get_button(first,2,0,&out) && out==99);
    for (uint32_t frame=11;frame<=14;frame++)
        CHECK(!cup_rewired_buttons_step(gen,frame,snapshots,2,rejects_unknown,0) && !failure);
    CHECK(!cup_rewired_buttons_step(gen,20,snapshots,2,rejects_reentry,0) && calls==6 && !failure);
    CHECK(!cup_rewired_buttons_step(gen,20,snapshots,2,should_not_run,0));
    CHECK(!cup_rewired_buttons_step(gen,21,snapshots,2,retires,0) && calls==7 && !failure);
    CHECK(!cup_rewired_buttons_step(gen,100,snapshots,2,should_not_run,0));
    gen=cup_rt_generation();
    CHECK(!cup_rewired_buttons_bind(gen,profiles,2)); /* previous arena */
    first=cup_rt_new(CUP_REWIRED_PLAYER_TAG,4);
    profiles[0]=(CupRewiredButtonProfile){first,actions1,1};
    CHECK(cup_rewired_buttons_bind(gen,profiles,1));
    snapshots[0]=(CupRewiredButtonSnapshot){first,words0,1};
    CHECK(cup_rewired_buttons_step(gen,0,snapshots,1,reborn,0) && calls==8 && !failure);
    return 0;
}
