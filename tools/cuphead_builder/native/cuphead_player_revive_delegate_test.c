#include "cuphead_player_revive_delegate.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
#include "cuphead_object_arena.h"

#define CHECK(p) do { if (!(p)) return __LINE__; } while (0)
#define GROUND UINT32_C(0x02000a1d)
#define PLANE UINT32_C(0x02000a99)
#define ARCADE UINT32_C(0x020009dd)

static _Alignas(8) unsigned char arena[768],replacement[768];
static unsigned char *ground;
static uint32_t order,bad;

static int exact(CupReviveVector3 p)
{
    return p.w[0]==0x80000000u && p.w[1]==0x7fa00001u && p.w[2]==0x3f880001u;
}

static void pre(unsigned char *receiver,CupReviveVector3 p)
{
    if (receiver!=ground || !exact(p)) bad|=1;
    p.w[0]=0; /* Modifying a by-value parameter cannot affect the next call. */
    order=order*10+(p.w[0]==0 ? 1u : 9u);
}
static void revive_ground(unsigned char *receiver,CupReviveVector3 p)
{
    if (receiver!=ground || !exact(p)) bad|=2;
    order=order*10+2;
}
static void revive_plane(unsigned char *receiver,CupReviveVector3 p)
{
    if (!receiver || !exact(p)) bad|=4;
    order=order*10+3;
}
static void revive_arcade(unsigned char *receiver,CupReviveVector3 p)
{
    if (!receiver || !exact(p)) bad|=8;
    order=order*10+4;
}

int main(void)
{
    /* C thunks/token fixtures, not asserted to be original MethodDefs. */
    static CupPlayerReviveTarget targets[]={
        {CUP_REVIVE_PRE_SLOT,GROUND,0x06000001u,pre},
        {CUP_REVIVE_PRE_SLOT,PLANE,0x06000001u,pre},
        {CUP_REVIVE_PRE_SLOT,ARCADE,0x06000001u,pre},
        {CUP_REVIVE_MAIN_SLOT,GROUND,0x06000002u,revive_ground},
        {CUP_REVIVE_MAIN_SLOT,PLANE,0x06000003u,revive_plane},
        {CUP_REVIVE_MAIN_SLOT,ARCADE,0x06000004u,revive_arcade},
    };
    const CupReviveVector3 position={{0x80000000u,0x7fa00001u,0x3f880001u}};
    CHECK(!cup_player_revive_bind_targets(targets,6));
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    CHECK(!cup_player_revive_bind_targets(targets,5));
    targets[3].method=targets[0].method;
    targets[3].thunk=targets[0].thunk;
    CHECK(!cup_player_revive_bind_targets(targets,6));
    targets[3].method=0x06000002u;
    targets[3].thunk=revive_ground;
    CHECK(cup_player_revive_bind_targets(targets,6) && !cup_player_revive_bind_targets(targets,6));
    unsigned char *go=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    ground=cup_rt_new(GROUND,4);
    unsigned char *plane=cup_rt_new(PLANE,4);
    CHECK(go && ground && plane && cup_u_register(go,go) && cup_u_register(ground,go));
    CupPlayerReviveBinding a,b,c;
    CHECK(!cup_player_revive_resolve(CUP_REVIVE_PRE_SLOT,0,&a));
    CHECK(!cup_player_revive_resolve(CUP_REVIVE_MAIN_SLOT,plane,&a));
    CHECK(!cup_player_revive_resolve(0x06003b35u,ground,&a));
    CHECK(cup_u_register(plane,go) && cup_player_revive_resolve(CUP_REVIVE_PRE_SLOT,ground,&a) &&
          cup_player_revive_resolve(CUP_REVIVE_MAIN_SLOT,ground,&b) &&
          cup_player_revive_resolve(CUP_REVIVE_MAIN_SLOT,plane,&c));
    CHECK(a.method==0x06000001u && b.method==0x06000002u && c.method==0x06000003u);
    CHECK(!cup_player_revive_delegate_new(plane,&a));
    unsigned char *first=cup_player_revive_delegate_new(ground,&a);
    unsigned char *second=cup_player_revive_delegate_new(ground,&b);
    unsigned char *third=cup_player_revive_delegate_new(plane,&c);
    unsigned char *equal_first=cup_player_revive_delegate_new(ground,&a);
    CHECK(first && second && third && equal_first && first!=equal_first);
    CHECK(!cup_delegate_invoke(CUP_ON_REVIVE_HANDLER_TAG,first,0));
    CHECK(!cup_player_revive_delegate_invoke(0,position));
    unsigned char *wrong=cup_delegate_bind_revive_vec3(plane,b.method);
    CHECK(wrong && !cup_player_revive_delegate_validate(wrong));
    unsigned char *sequence=0,*out=0;
    CHECK(cup_delegate_combine(CUP_ON_REVIVE_HANDLER_TAG,first,wrong,&sequence));
    CHECK(!cup_player_revive_delegate_invoke(sequence,position) && !order);
    CHECK(cup_delegate_combine(CUP_ON_REVIVE_HANDLER_TAG,first,second,&sequence));
    CHECK(cup_delegate_combine(CUP_ON_REVIVE_HANDLER_TAG,sequence,third,&sequence));
    unsigned char *wrong_type=cup_delegate_bind_death_i4(ground,0x06000001u);
    CHECK(wrong_type && !cup_player_revive_delegate_validate(wrong_type));
    CHECK(!cup_delegate_remove(CUP_ON_REVIVE_HANDLER_TAG,sequence,wrong_type,&out) && !out);
    CHECK(cup_u_finalize_destroy(plane) && cup_player_revive_delegate_invoke(sequence,position));
    CHECK(order==123 && !bad && exact(position));
    CHECK(cup_delegate_remove(CUP_ON_REVIVE_HANDLER_TAG,sequence,equal_first,&out));
    CHECK(cup_player_revive_delegate_invoke(out,position) && order==12323 && !bad);
    CHECK(cup_rt_bind_arena(replacement,sizeof replacement));
    CHECK(!cup_player_revive_delegate_new(ground,&a) && !cup_player_revive_delegate_invoke(sequence,position));
    return 0;
}
