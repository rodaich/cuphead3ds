#include "cuphead_player_revive_field.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
#include "cuphead_object_arena.h"

#define CHECK(p) do { if (!(p)) return __LINE__; } while (0)
#define GROUND UINT32_C(0x02000a1d)
#define EFFECT UINT32_C(0x02000a09)
#define PRE CUP_REVIVE_PRE_SLOT
#define MAIN CUP_REVIVE_MAIN_SLOT
#define PRE_OFF 12u
#define MAIN_OFF 20u

static _Alignas(8) unsigned char arena[768],replacement[768];
static unsigned char *effect,*receiver,*new_handler,*main_handler;
static unsigned order,source_calls,bad,mode;
static int exact(CupReviveVector3 p)
{
    return p.w[0]==0x80000000u && p.w[1]==0x3f800001u && p.w[2]==0x7fa00081u;
}
static void pre(unsigned char *p,CupReviveVector3 position)
{
    if(p!=receiver || !exact(position)) bad=1;
    order=order*10+1;
}
static void main_thunk(unsigned char *p,CupReviveVector3 position)
{
    unsigned char *seen=0;
    if(p!=receiver || !exact(position) ||
        !cup_player_revive_field_read(effect,MAIN,&seen) || seen!=new_handler)
        bad=1;
    order=order*10+2;
    /* Original unconditional clear also removes a reentrant subscription. */
    if (!cup_player_revive_field_add(effect,MAIN,main_handler))
        bad=1;
}
static void unused(unsigned char *p,CupReviveVector3 v) { (void)p; (void)v; bad=1; }
static int source(unsigned char *owner,CupReviveVector3 *out,void *ctx)
{
    if(owner!=effect || ctx!=effect)
        return 0;
    ++source_calls;
    if(mode==1)
        return 0;
    if(mode==2) {
        unsigned char *seen=0;
        if(!cup_player_revive_field_compare_exchange(effect,MAIN,new_handler,main_handler,&seen) ||
           seen!=main_handler)
            return 0;
    }
    *out=(CupReviveVector3){{0x80000000u,0x3f800001u,0x7fa00081u}};
    return 1;
}

int main(void)
{
    static const CupPlayerReviveFieldABI abi={EFFECT,CUP_ON_REVIVE_HANDLER_TAG,36,PRE_OFF,MAIN_OFF};
    static const CupPlayerReviveFieldABI alias={EFFECT,CUP_ON_REVIVE_HANDLER_TAG,36,PRE_OFF,PRE_OFF};
    static const CupPlayerReviveFieldABI oob={EFFECT,CUP_ON_REVIVE_HANDLER_TAG,36,PRE_OFF,36};
    static const CupPlayerReviveTarget targets[]={
        {PRE,GROUND,0x06000001u,pre},{PRE,0x02000a99u,0x06000001u,pre},{PRE,0x020009ddu,0x06000001u,pre},
        {MAIN,GROUND,0x06000002u,main_thunk},{MAIN,0x02000a99u,0x06000003u,unused},{MAIN,0x020009ddu,0x06000003u,unused}
    };
    CHECK(!cup_player_revive_bind_field(&abi) && cup_rt_bind_arena(arena,sizeof arena));
    CHECK(!cup_player_revive_bind_field(&alias) && !cup_player_revive_bind_field(&oob));
    CHECK(cup_player_revive_bind_field(&abi) && !cup_player_revive_bind_field(&abi));
    unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    receiver=cup_rt_new(GROUND,4);
    effect=cup_rt_new(EFFECT,36);
    unsigned char *other=cup_rt_new(EFFECT,36),*detached=cup_rt_new(EFFECT,36),*short_effect=cup_rt_new(EFFECT,20);
    CHECK(owner && receiver && effect && other && detached && short_effect);
    CHECK(cup_u_register(owner,owner) && cup_u_register(receiver,owner) && cup_u_register(effect,owner));
    CHECK(cup_u_register(other,owner) && cup_u_register(short_effect,owner));
    unsigned char *observed=owner;
    CHECK(!cup_player_revive_field_read(detached,PRE,&observed) && observed==owner);
    CHECK(!cup_player_revive_field_read(short_effect,MAIN,&observed) && observed==owner);
    CHECK(!cup_player_revive_field_read(effect,0,&observed) && observed==owner);
    CHECK(cup_player_revive_field_dispatch(effect,MAIN,source,effect) && !source_calls);
    CHECK(cup_player_revive_bind_targets(targets,6));
    CupPlayerReviveBinding a,b;
    CHECK(cup_player_revive_resolve(PRE,receiver,&a) && cup_player_revive_resolve(MAIN,receiver,&b));
    unsigned char *pre_handler=cup_player_revive_delegate_new(receiver,&a);
    main_handler=cup_player_revive_delegate_new(receiver,&b);
    new_handler=cup_player_revive_delegate_new(receiver,&b);
    CHECK(pre_handler && main_handler && new_handler && main_handler!=new_handler);
    effect[PRE_OFF-1]=0xa5; effect[MAIN_OFF+4]=0x5a;
    CHECK(cup_player_revive_field_add(effect,PRE,pre_handler));
    CHECK(cup_player_revive_field_add(effect,MAIN,main_handler));
    CHECK(cup_player_revive_field_read(other,PRE,&observed) && !observed);
    CHECK(cup_player_revive_field_compare_exchange(effect,MAIN,0,new_handler,&observed) && observed==main_handler);
    CHECK(cup_player_revive_field_read(effect,MAIN,&observed) && observed==main_handler);
    CHECK(cup_player_revive_field_dispatch(effect,PRE,source,effect) && order==1 && source_calls==1);
    CHECK(cup_player_revive_field_read(effect,PRE,&observed) && observed==pre_handler);
    mode=1;
    CHECK(!cup_player_revive_field_dispatch(effect,MAIN,source,effect) && order==1 && source_calls==2);
    CHECK(cup_player_revive_field_read(effect,MAIN,&observed) && observed==main_handler);
    mode=2;
    CHECK(cup_player_revive_field_dispatch(effect,MAIN,source,effect) && order==12 && source_calls==3 && !bad);
    CHECK(cup_player_revive_field_read(effect,MAIN,&observed) && !observed);
    CHECK(cup_player_revive_field_read(effect,PRE,&observed) && observed==pre_handler);
    CHECK(effect[PRE_OFF-1]==0xa5 && effect[MAIN_OFF+4]==0x5a);
    CHECK(cup_player_revive_field_remove(effect,PRE,pre_handler));
    CHECK(cup_player_revive_field_read(effect,PRE,&observed) && !observed);
    CHECK(cup_rt_store_ref(effect+MAIN_OFF,main_handler,CUP_ON_REVIVE_HANDLER_TAG));
    CHECK(cup_player_revive_field_read(effect,MAIN,&observed) && observed==main_handler);
    while(cup_rt_new(0x02000af0u,4)) {}
    CHECK(!cup_player_revive_field_add(effect,MAIN,new_handler));
    CHECK(cup_player_revive_field_read(effect,MAIN,&observed) && observed==main_handler);
    CHECK(cup_rt_bind_arena(replacement,sizeof replacement) && !cup_player_revive_field_read(effect,MAIN,&observed));
    CHECK(observed==main_handler && cup_player_revive_bind_field(&abi) && !cup_player_revive_field_add(effect,MAIN,main_handler));
    return 0;
}
