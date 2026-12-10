#include "cuphead_dialoguer_initialize.h"
#include "cuphead_object_arena.h"

#define SUB(i,s) {i,0x0600460du+3u*(i),0x06004665u+4u*(i),0x0600464du+3u*(i), \
                  0x02000b63u+(i),0x04004c62u+(i),s}
static const CupDialoguerSubscription sites[CUP_DIALOGUER_SUBSCRIPTIONS]={
    SUB(0,CUP_DIALOGUER_VOID), SUB(1,CUP_DIALOGUER_VOID), SUB(2,CUP_DIALOGUER_VOID),
    SUB(3,CUP_DIALOGUER_TEXT_PHASE), SUB(4,CUP_DIALOGUER_VOID), SUB(5,CUP_DIALOGUER_VOID),
    SUB(6,CUP_DIALOGUER_VOID), SUB(7,CUP_DIALOGUER_TWO_STRINGS)
};
#undef SUB

static uint32_t generation,ready,busy,bound_generation;
static CupDialoguerInitServices bound;
static unsigned char *events,*data;
static unsigned char *volatile subscriptions[CUP_DIALOGUER_SUBSCRIPTIONS];

static int exact_payload(const unsigned char *p,uint32_t tag,uint32_t width)
{
    uint32_t bytes;
    return cup_rt_read_payload_size(p,tag,&bytes) && (!width || bytes==width);
}

static int make_current(uint32_t current)
{
    if (!current)
        return 0;
    if (generation!=current) {
        if (busy) /* A provider illegally rebound the arena during a callback. */
            return 0;
        ready=0;
        events=0;
        data=0;
        for (uint32_t i=0;i<CUP_DIALOGUER_SUBSCRIPTIONS;++i)
            subscriptions[i]=0;
        generation=current;
    }
    return 1;
}

int cup_dialoguer_read_state(CupDialoguerState *out)
{
    if (!out || !make_current(cup_rt_generation()) ||
        (events && !exact_payload(events,CUP_DIALOGUER_EVENTS_TAG,32)) ||
        (data && !exact_payload(data,CUP_DIALOGUER_DATA_TAG,12)))
        return 0;
    out->events=events;
    out->data=data;
    out->ready=ready;
    return 1;
}

int cup_dialoguer_read_subscription(uint32_t index,unsigned char **snapshot)
{
    if (!snapshot || index>=CUP_DIALOGUER_SUBSCRIPTIONS || !make_current(cup_rt_generation()) ||
        (subscriptions[index] && !exact_payload(subscriptions[index],sites[index].delegate_type,0)))
        return 0;
    *snapshot=subscriptions[index];
    return 1;
}

int cup_dialoguer_bind_initialize_services(const CupDialoguerInitServices *services)
{
    uint32_t current=cup_rt_generation();
    if (!current || busy || current==bound_generation || !services ||
        !services->load_authored_data || !services->bind_handler || !services->combine)
        return 0;
    bound.context=services->context;
    bound.load_authored_data=services->load_authored_data;
    bound.bind_handler=services->bind_handler;
    bound.combine=services->combine;
    bound_generation=current;
    return 1;
}

int cup_dialoguer_initialize_bound(void)
{
    const uint32_t current=cup_rt_generation();
    return current && current==bound_generation && cup_dialoguer_initialize(&bound);
}

int cup_dialoguer_initialize(const CupDialoguerInitServices *services)
{
    uint32_t current=cup_rt_generation();
    if (!make_current(current) || busy)
        return 0;
    if (ready)
        return 1;
    if (!services || !services->load_authored_data || !services->bind_handler || !services->combine)
        return 0;
    busy=1;
    int result=0;
    unsigned char *fresh=cup_rt_new(CUP_DIALOGUER_EVENTS_TAG,32);
    if (!fresh)
        goto done;
    /* Original Object constructor has no effects; the arena has already
     * zeroed all eight original DialoguerEvents instance delegate fields. */
    events=fresh;
    unsigned char *loaded=0;
    if (!services->load_authored_data(services->context,&loaded) || current!=cup_rt_generation() ||
        !exact_payload(loaded,CUP_DIALOGUER_DATA_TAG,12))
        goto done;
    data=loaded;
    for (uint32_t i=0;i<CUP_DIALOGUER_SUBSCRIPTIONS;++i) {
        const CupDialoguerSubscription *site=sites+i;
        unsigned char *incoming=0;
        uint32_t checkpoint=cup_rt_allocation_checkpoint();
        if (!services->bind_handler(services->context,site,events,&incoming) ||
            !cup_rt_payload_allocated_after(incoming,site->delegate_type,current,checkpoint))
            goto done;
        unsigned char *old=subscriptions[i], *next=incoming;
        if (old) {
            checkpoint=cup_rt_allocation_checkpoint();
            if (!exact_payload(old,site->delegate_type,0) ||
                !services->combine(services->context,site,old,incoming,&next) ||
                next==old || next==incoming ||
                !cup_rt_payload_allocated_after(next,site->delegate_type,current,checkpoint))
                goto done;
        }
        /* Same success order as closed Delegate.Combine + CompareExchange
         * under this backend's required exclusive single-thread contract. */
        subscriptions[i]=next;
    }
    ready=1;
    result=1;
done:
    busy=0;
    return result;
}
