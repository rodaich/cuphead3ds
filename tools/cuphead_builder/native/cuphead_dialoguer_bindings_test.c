#include "cuphead_delegate.h"
#include "cuphead_dialoguer_bindings.h"
#include "cuphead_object_arena.h"

static _Alignas(8) unsigned char arena[8192];
static uint32_t calls, fixture_blocked;

static int source(void *ctx,unsigned char **out)
{
    if (ctx || fixture_blocked) return 0;
    ++calls;
    *out=cup_rt_new(CUP_DIALOGUER_DATA_TAG,12u);
    return *out!=0;
}

typedef struct {
    unsigned char *first,*second;
    uint32_t method,count;
} Expected;

static int inspect(unsigned char *receiver,uint32_t method,void *ctx,int invoke)
{
    Expected *e=ctx;
    if (invoke || method!=e->method || e->count>=2 ||
        receiver!=(e->count?e->second:e->first)) return 0;
    ++e->count;
    return 1;
}

int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena) ||
        cup_dialoguer_initialize_bound() || !cup_dialoguer_bind_authored_resource(0,source)) return 1;
    fixture_blocked=1;
    if (cup_dialoguer_initialize_bound() || calls) return 2;
    fixture_blocked=0;
    if (!cup_dialoguer_initialize_bound() || !cup_dialoguer_initialize_bound() || calls!=1) return 3;
    CupDialoguerState s;
    if (!cup_dialoguer_read_state(&s) || !s.ready) return 4;
    unsigned char *second=cup_rt_new(CUP_DIALOGUER_EVENTS_TAG,32u);
    unsigned char *impostor=cup_rt_new(CUP_DIALOGUER_EVENTS_TAG,16u);
    if (!second || !impostor) return 5;
    for (uint32_t i=0;i<CUP_DIALOGUER_SUBSCRIPTIONS;++i) {
        const uint32_t tag=CUP_DIALOGUER_DELEGATE_FIRST+i, method=0x0600460du+3u*i;
        unsigned char *first=0,*combined=0;
        Expected e={s.events,second,method,0};
        if (!cup_dialoguer_read_subscription(i,&first) ||
            !cup_delegate_inspect_dialoguer(tag,first,inspect,&e) || e.count!=1 ||
            cup_delegate_bind_dialoguer(tag,impostor,method) ||
            cup_delegate_bind_dialoguer(tag,second,method+1) ||
            cup_delegate_invoke(tag,first,0)) return 6;
        unsigned char *right=cup_delegate_bind_dialoguer(tag,second,method);
        if (!right || !cup_delegate_combine(tag,first,right,&combined) ||
            !combined || combined==first || combined==right) return 7;
        e.count=0;
        if (!cup_delegate_inspect_dialoguer(tag,combined,inspect,&e) || e.count!=2) return 8;
    }
    return 0;
}
