#include "cuphead_level_stats_event.h"
#include "cuphead_object_arena.h"

static _Alignas(8) unsigned char arena[8192];
static CupLevelStatsEvent win,lose;
static unsigned char *first,*second;
static unsigned calls,checked;
static unsigned char *observed[4];
static uint32_t wanted;
static int remove_during_callback, reject_second;

static int dispatch(unsigned char *target,uint32_t method,void *unused,int invoke)
{
    (void)unused;
    if ((target!=first && target!=second) || method!=wanted)
        return 0;
    if (!invoke) {
        ++checked;
        return !(reject_second && target==second);
    }
    if (calls>=4)
        return 0;
    observed[calls++]=target;
    if (remove_during_callback && target==first) {
        remove_during_callback=0;
        return cup_level_stats_event_update(&win,second,0);
    }
    return 1;
}

int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena) ||
        !cup_level_stats_event_init(&win,CUP_LEVEL_STATS_WIN) ||
        !cup_level_stats_event_init(&lose,CUP_LEVEL_STATS_LOSE))
        return 1;
    first=cup_rt_new(CUP_LEVEL_STATS_RECEIVER,4u);
    second=cup_rt_new(CUP_LEVEL_STATS_RECEIVER,4u);
    unsigned char *wrong=cup_rt_new(0x02000200u,4u);
    wanted=CUP_LEVEL_STATS_WIN;
    if (!first || !second || !wrong || cup_level_stats_event_update(&win,wrong,1) ||
        cup_delegate_bind_level_stats_action(first,0x060042cfu) ||
        cup_level_stats_event_update(&win,first,2) ||
        !cup_level_stats_event_invoke(&win,dispatch,0) || checked || calls)
        return 2;
    if (!cup_level_stats_event_update(&win,first,1) ||
        !cup_level_stats_event_update(&win,second,1) ||
        !cup_level_stats_event_update(&win,first,1) ||
        !cup_level_stats_event_update(&lose,second,1))
        return 3;

    /* Equality is by method and recipient. Removal uses a fresh closure,
       chooses the last match and leaves the earlier first handler intact. */
    if (!cup_level_stats_event_update(&win,first,0))
        return 4;
    reject_second=1;
    if (cup_level_stats_event_invoke(&win,dispatch,0) || calls || checked!=2)
        return 5;

    reject_second=0;
    checked=0;
    remove_during_callback=1;
    if (!cup_level_stats_event_invoke(&win,dispatch,0) || checked!=2 || calls!=2 ||
        observed[0]!=first || observed[1]!=second)
        return 6; /* Removal in first callback cannot change the captured list. */
    calls=checked=0;
    if (!cup_level_stats_event_invoke(&win,dispatch,0) || checked!=1 || calls!=1 || observed[0]!=first)
        return 7;
    wanted=CUP_LEVEL_STATS_LOSE;
    calls=checked=0;
    if (!cup_level_stats_event_invoke(&lose,dispatch,0) || checked!=1 || calls!=1 || observed[0]!=second)
        return 8;
    unsigned char *wrong_method=cup_delegate_bind_level_stats_action(first,CUP_LEVEL_STATS_WIN);
    if (!wrong_method || !cup_damage_event_add(&lose.event,wrong_method))
        return 9;
    calls=0;
    if (cup_level_stats_event_invoke(&lose,dispatch,0) || calls ||
        cup_delegate_invoke(CUP_LEVEL_STATS_ACTION_TAG,wrong_method,0))
        return 10; /* Wrong slot method; never invoke through another ABI. */
    if (!cup_rt_bind_arena(arena,sizeof arena) || cup_level_stats_event_update(&win,first,1) ||
        cup_level_stats_event_invoke(&win,dispatch,0))
        return 11;
    return 0;
}
