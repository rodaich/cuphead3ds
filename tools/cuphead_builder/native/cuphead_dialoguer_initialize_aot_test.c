#include "cuphead_dialoguer_initialize.h"
#include "cuphead_object_arena.h"

#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
static _Alignas(8) unsigned char arena[4096];
static unsigned loads, calls;

extern void cup_aot_060045f7(void);

static int resource(void *context,unsigned char **out)
{
    if (context!=arena || calls || !out)
        return 0;
    ++loads;
    *out=cup_rt_new(CUP_DIALOGUER_DATA_TAG,12);
    return !!*out;
}
static int handler(void *context,const CupDialoguerSubscription *site,unsigned char *events,
                   unsigned char **out)
{
    if (context!=arena || calls>=8 || site->index!=calls || !out ||
        cup_rt_typeof(events)!=CUP_DIALOGUER_EVENTS_TAG)
        return 0;
    ++calls;
    *out=cup_rt_new(site->delegate_type,8);
    return !!*out;
}
static int no_existing(void *context,const CupDialoguerSubscription *site,
                       unsigned char *old,unsigned char *incoming,unsigned char **out)
{
    (void)context;(void)site;(void)old;(void)incoming;(void)out;
    return 0;
}

int main(void)
{
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    const CupDialoguerInitServices services={arena,resource,handler,no_existing};
    CHECK(!cup_dialoguer_initialize_bound() && !loads && !calls);
    CHECK(cup_dialoguer_bind_initialize_services(&services));
    cup_aot_060045f7();
    CHECK(loads==1 && calls==8);
    CupDialoguerState state;
    CHECK(cup_dialoguer_read_state(&state) && state.ready && state.events && state.data);
    cup_aot_060045f7();
    CHECK(loads==1 && calls==8);
    return 0;
}
