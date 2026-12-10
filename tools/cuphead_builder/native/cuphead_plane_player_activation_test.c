#include "cuphead_gameobject_activation.h"
#include "cuphead_level_current.h"
#include "cuphead_object_arena.h"
#include "cuphead_player_manager_players.h"
#include "cuphead_unity_create.h"

#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
static _Alignas(8) unsigned char arena[1024];
static unsigned char *owners[3];
static unsigned count_events, expected;
extern void cup_aot_060040b8(unsigned char *);
extern void cup_aot_0600126a(unsigned char *);

static int prepare(void *ctx,const unsigned char *owner,uint32_t old,uint32_t active,
                   const CupActiveChange *changes,uint32_t count)
{
    if (ctx!=arena || count!=1 || changes[0].owner!=owner || changes[0].was_active_in_hierarchy!=old
        || changes[0].next_active_in_hierarchy!=active || old==active || count_events>=4)
        return 0;
    return count_events<3 ? active==0 && owner==owners[count_events] :
                            active==1 && owner==owners[expected];
}

static int commit(void *ctx,const unsigned char *owner,uint32_t active,
                  const CupActiveChange *changes,uint32_t count)
{
    uint32_t observed;
    (void)changes;
    ++count_events;
    return ctx==arena && count==1 && cup_u_read_gameobject_active_self(owner,&observed) && observed==active;
}

int main(void)
{
    CHECK(cup_rt_bind_arena(arena,sizeof arena) && cup_u_begin_level_current(cup_rt_generation()));
    unsigned char *anim=cup_rt_new(0x02000a91u,20), *actor=cup_rt_new(0x02000a99u,8);
    unsigned char *stats=cup_rt_new(0x02000ad3u,4), *level=cup_rt_new(0x02000491u,4);
    unsigned char *level_owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *level_transform=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    CHECK(anim && actor && stats && level && level_owner && level_transform
          && cup_u_register(level_owner,level_owner) && cup_u_register(level_transform,level_owner)
          && cup_u_publish_gameobject_active_self(level_owner,1)
          && cup_u_register(anim,level_owner) && cup_u_register(actor,level_owner) && cup_u_register(stats,level_owner)
          && cup_u_register(level,level_owner));
    CHECK(cup_rt_store_ref(anim,actor,0x02000a99u) && cup_rt_store_ref(actor+4,stats,0x02000ad3u));
    cup_aot_0600126a(level);
    unsigned char *transforms[3];
    for (unsigned i=0;i<3;++i) {
        owners[i]=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
        transforms[i]=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
        CHECK(owners[i] && transforms[i] && cup_u_register(owners[i],owners[i])
              && cup_u_register(transforms[i],owners[i]) && cup_rt_store_ref(anim+4+4*i,transforms[i],CUP_NATIVE_TRANSFORM));
    }
    const CupTransformBoot rows[]={{level_transform,UINT32_MAX},{transforms[0],UINT32_MAX},
                                   {transforms[1],UINT32_MAX},{transforms[2],UINT32_MAX}};
    const CupGameObjectActivationServices services={arena,prepare,commit};
    CHECK(cup_u_publish_transform_hierarchy(rows,4,CUP_NATIVE_TRANSFORM) && cup_u_bind_gameobject_activation(&services));
    for (unsigned id=0;id<2;++id)
        for (unsigned mug=0;mug<2;++mug)
            for (unsigned chalice=0;chalice<2;++chalice)
                for (unsigned started=0;started<2;++started) {
                    actor[0]=id; stats[0]=chalice; level[0]=started;
                    CHECK(cup_u_write_player1_is_mugman(mug));
                    expected=chalice ? 2 : id!=mug;
                    for (unsigned i=0;i<3;++i)
                        CHECK(cup_u_publish_gameobject_active_self(owners[i],1));
                    count_events=0;
                    cup_aot_060040b8(anim);
                    CHECK(count_events==3+started);
                    const uint32_t selected=(uint32_t)anim[16]|(uint32_t)anim[17]<<8|
                        (uint32_t)anim[18]<<16|(uint32_t)anim[19]<<24;
                    CHECK(selected==(uint32_t)(uintptr_t)transforms[expected]);
                    for (unsigned i=0;i<3;++i) {
                        uint32_t observed;
                        CHECK(cup_u_read_gameobject_active_self(owners[i],&observed)
                              && observed==(started && i==expected));
                    }
                }
    return 0;
}
