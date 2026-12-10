#include "cuphead_dialoguer_initialize.h"
#include "cuphead_object_arena.h"

static _Alignas(8) unsigned char arena[4096], replacement[4096];
#define CHECK(condition) do { if (!(condition)) return __LINE__; } while (0)

typedef struct {
    uint32_t calls, next, combines, loads;
    int fail_at, wrong_type, rebind;
    unsigned char *active, *loaded, *first[8];
} Fixture;
static const CupDialoguerInitServices *current_services;
static Fixture f={.fail_at=3};

static int load(void *arg,unsigned char **out)
{
    Fixture *f=arg;
    CupDialoguerState s;
    if (!cup_dialoguer_read_state(&s) || s.ready || !s.events ||
        s.events==f->active || s.data!=f->loaded ||
        cup_dialoguer_initialize(current_services))
        return 0;
    for (unsigned i=0;i<32;++i)
        if (s.events[i]) return 0;
    ++f->loads;
    f->next=0;
    f->active=s.events;
    f->loaded=cup_rt_new(CUP_DIALOGUER_DATA_TAG,12);
    *out=f->loaded;
    return !!*out;
}

static int bind(void *arg,const CupDialoguerSubscription *site,unsigned char *events,unsigned char **out)
{
    Fixture *f=arg;
    CupDialoguerState s;
    if (!cup_dialoguer_read_state(&s) || !s.data || s.data!=f->loaded ||
        s.ready || s.events!=events || events!=f->active ||
        site->index!=f->next || site->handler!=0x0600460du+3u*f->next ||
        site->constructor!=0x06004665u+4u*f->next || site->add!=0x0600464du+3u*f->next ||
        site->delegate_type!=0x02000b63u+f->next || site->static_field!=0x04004c62u+f->next ||
        site->shape!=(f->next==3 ? CUP_DIALOGUER_TEXT_PHASE :
                      f->next==7 ? CUP_DIALOGUER_TWO_STRINGS : CUP_DIALOGUER_VOID))
        return 0;
    if ((int)f->next==f->fail_at)
        return 0;
    if (f->rebind && !cup_rt_bind_arena(replacement,sizeof replacement))
        return 0;
    unsigned char *leaf=cup_rt_new(site->delegate_type+(f->wrong_type ? 1u : 0u),8);
    if (!leaf || !cup_rt_store_ref(leaf,events,CUP_DIALOGUER_EVENTS_TAG))
        return 0;
    if (f->loads==1)
        f->first[f->next]=leaf;
    *out=leaf;
    ++f->next;
    ++f->calls;
    return 1;
}

static int combine(void *arg,const CupDialoguerSubscription *site,
                   unsigned char *old,unsigned char *fresh,unsigned char **out)
{
    Fixture *f=arg;
    unsigned char *published=0;
    if (f->loads!=2 || site->index!=f->combines || site->index>=3 ||
        !cup_dialoguer_read_subscription(site->index,&published) ||
        published!=old || old!=f->first[site->index] || old==fresh) return 0;
    unsigned char *updated=cup_rt_new(site->delegate_type,8);
    if (!updated || !cup_rt_store_ref(updated,old,site->delegate_type) ||
        !cup_rt_store_ref(updated+4,fresh,site->delegate_type)) return 0;
    ++f->combines;
    *out=updated;
    return 1;
}

int main(void)
{
    CHECK(cup_rt_bind_arena(arena,32));
    CupDialoguerInitServices services={&f,load,bind,combine};
    current_services=&services;
    CupDialoguerState state;
    CHECK(!cup_dialoguer_initialize(&services));
    CHECK(cup_dialoguer_read_state(&state) && !state.ready && !state.events && !state.data && !f.loads);
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    CHECK(!cup_dialoguer_initialize(0) && !cup_dialoguer_initialize_bound());
    CHECK(!cup_dialoguer_bind_initialize_services(0) && cup_dialoguer_bind_initialize_services(&services)
          && !cup_dialoguer_bind_initialize_services(&services));
    CHECK(!cup_dialoguer_initialize_bound());
    CHECK(cup_dialoguer_read_state(&state) && !state.ready && state.events==f.active && state.data==f.loaded);
    CHECK(f.loads==1 && f.calls==3 && !f.combines);
    unsigned char *first_events=state.events, *snapshot=0;
    for (unsigned i=0;i<8;++i)
        CHECK(cup_dialoguer_read_subscription(i,&snapshot) && snapshot==(i<3 ? f.first[i] : 0));
    f.fail_at=-1;
    CHECK(cup_dialoguer_initialize_bound());
    CHECK(cup_dialoguer_read_state(&state) && state.ready && state.events!=first_events && state.data==f.loaded);
    CHECK(f.loads==2 && f.calls==11 && f.combines==3);
    for (unsigned i=0;i<8;++i)
        CHECK(cup_dialoguer_read_subscription(i,&snapshot) && snapshot && snapshot!=f.first[i]);
    CHECK(cup_dialoguer_initialize(0) && cup_dialoguer_initialize_bound());
    CHECK(f.loads==2 && f.calls==11);
    CHECK(cup_rt_bind_arena(replacement,sizeof replacement));
    CHECK(!cup_dialoguer_initialize_bound());
    CHECK(cup_dialoguer_read_state(&state) && !state.ready && !state.events && !state.data);
    CHECK(cup_dialoguer_read_subscription(0,&snapshot) && !snapshot);
    f.active=0; f.loaded=0; f.wrong_type=1;
    CHECK(!cup_dialoguer_initialize(&services));
    CHECK(cup_dialoguer_read_state(&state) && !state.ready && state.events && state.data);
    CHECK(cup_dialoguer_read_subscription(0,&snapshot) && !snapshot);
    f.active=0; f.loaded=0; f.wrong_type=0; f.rebind=1;
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    CHECK(!cup_dialoguer_initialize(&services));
    CHECK(cup_dialoguer_read_state(&state) && !state.ready && !state.events && !state.data);
    return 0;
}
