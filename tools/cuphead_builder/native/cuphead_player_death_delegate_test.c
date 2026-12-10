#include "cuphead_player_death_delegate.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
#include "cuphead_object_arena.h"

#define CHECK(p) do { if (!(p)) return __LINE__; } while (0)
#define GROUND UINT32_C(0x02000a1d)
#define PLANE UINT32_C(0x02000a99)
#define ARCADE UINT32_C(0x020009dd)
/* These stand-ins are intentionally not original MethodDefs. */
#define MG UINT32_C(0x06000ab1)
#define MP UINT32_C(0x06000ab2)
#define MA UINT32_C(0x06000ab3)

static _Alignas(8) unsigned char arena[1024], replacement[1024];
static unsigned char *gr,*pl,*remove;
static CupPlayerDeathEvent event;
static uint32_t order, bad;

static void ground(unsigned char *p,uint32_t value)
{
    if(p!=gr || value!=0x80000001u || !cup_player_death_event_remove(&event,remove))
        bad=1;
    order=order*10+1;
}

static void plane(unsigned char *p,uint32_t value)
{
    if(p!=pl || value!=0x80000001u)
        bad=1;
    order=order*10+2;
}

static void arcade(unsigned char *p,uint32_t value)
{
    (void)p;
    (void)value;
    bad=1;
}

int main(void)
{
    static const CupPlayerDeathTarget targets[]={
        {GROUND,MG,ground},{ARCADE,MA,arcade},{PLANE,MP,plane},
    };
    static const CupPlayerDeathTarget duplicate[]={
        {GROUND,MG,ground},{ARCADE,MA,arcade},{GROUND,MP,plane},
    };
    CHECK(!cup_player_death_bind_targets(targets,3));
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    CupPlayerDeathBinding gb={0,99,98}, pb={0,0,0};
    CHECK(cup_player_death_event_init(&event) && cup_player_death_event_invoke(&event,7));
    unsigned char *go=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    gr=cup_rt_new(GROUND,4);
    pl=cup_rt_new(PLANE,4);
    CHECK(go && gr && pl && cup_u_register(go,go) && cup_u_register(gr,go));
    CHECK(!cup_player_death_bind_targets(targets,2) && !cup_player_death_bind_targets(duplicate,3));
    CHECK(cup_player_death_bind_targets(targets,3) && !cup_player_death_bind_targets(targets,3));
    CHECK(!cup_player_death_resolve(0,&gb) && gb.generation==99 && gb.method==98);
    CHECK(!cup_player_death_resolve(go,&gb) && !cup_player_death_resolve(pl,&pb));
    CHECK(cup_u_register(pl,go));
    CHECK(cup_player_death_resolve(gr,&gb) && gb.method==MG);
    CHECK(cup_player_death_resolve(pl,&pb) && pb.method==MP);
    CHECK(!cup_player_death_delegate_new(pl,&gb));
    unsigned char *g=cup_player_death_delegate_new(gr,&gb);
    unsigned char *p=cup_player_death_delegate_new(pl,&pb);
    remove=cup_player_death_delegate_new(pl,&pb);
    CHECK(g && p && remove && p!=remove);
    CHECK(!cup_delegate_bind(CUP_ON_PLAYER_DEATH_HANDLER_TAG,gr,0));
    CHECK(!cup_delegate_invoke(CUP_ON_PLAYER_DEATH_HANDLER_TAG,g,0));
    CHECK(!cup_player_death_delegate_invoke(0,9));
    unsigned char *fake=cup_rt_new(CUP_ON_PLAYER_DEATH_HANDLER_TAG,4);
    unsigned char *wrong=cup_delegate_bind_death_i4(pl,MG);
    CHECK(fake && wrong && !cup_player_death_event_add(&event,fake));
    CHECK(!cup_player_death_event_add(&event,wrong) && !cup_player_death_delegate_invoke(wrong,5));
    CHECK(cup_player_death_event_add(&event,g) && cup_player_death_event_add(&event,p));
    /* Already-bound Unity managed references are not replaced by fake null. */
    CHECK(cup_u_finalize_destroy(pl) && cup_u_equal(pl,0));
    CHECK(cup_player_death_event_invoke(&event,0x80000001u) && order==12 && !bad);
    CHECK(cup_player_death_event_invoke(&event,0x80000001u) && order==121 && !bad);
    CHECK(cup_rt_bind_arena(replacement,sizeof replacement));
    CHECK(!cup_player_death_event_invoke(&event,0));
    CHECK(!cup_player_death_delegate_new(gr,&gb));
    CHECK(!cup_player_death_delegate_invoke(p,0x80000001u) && order==121 && !bad);
    return 0;
}
