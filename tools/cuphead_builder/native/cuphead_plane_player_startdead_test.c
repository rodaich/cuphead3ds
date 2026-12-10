#include "cuphead_delegate.h"
#include "cuphead_gameobject_activation.h"
#include "cuphead_object_arena.h"
#include "cuphead_player_revive_delegate.h"
#include "cuphead_unity_create.h"
#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
static _Alignas(8) unsigned char arena[1024];
static unsigned char *owner;
static unsigned completed;
extern void cup_aot_06004107(unsigned char *);
extern int cup_install_original_player_revive_targets(void);

static int prepare(void *ctx,const unsigned char *object,uint32_t old,uint32_t active,
                   const CupActiveChange *changes,uint32_t count)
{
    return ctx==arena && object==owner && old==1 && active==0 && count==1 && changes[0].owner==owner
        && changes[0].was_active_in_hierarchy==1 && changes[0].next_active_in_hierarchy==0;
}
static int commit(void *ctx,const unsigned char *object,uint32_t active,
                  const CupActiveChange *changes,uint32_t count)
{
    uint32_t observed;
    (void)changes;
    completed++;
    return ctx==arena && object==owner && active==0 && count==1
        && cup_u_read_gameobject_active_self(owner,&observed) && observed==0;
}
static uint32_t word(const unsigned char *p)
{
    return p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
int main(void)
{
    CHECK(cup_rt_bind_arena(arena,sizeof arena) && cup_install_original_player_revive_targets());
    owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *transform=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    unsigned char *actor=cup_rt_new(0x02000a99u,12), *stats=cup_rt_new(0x02000ad3u,4);
    unsigned char *effect=cup_rt_new(0x02000a09u,16);
    CHECK(owner && transform && actor && stats && effect);
    CHECK(cup_u_register(owner,owner) && cup_u_register(transform,owner) && cup_u_register(actor,owner));
    const CupTransformBoot tree={transform,UINT32_MAX};
    const uint32_t original_world[]={0x3f800000u,0x41c80000u,0x40000000u}; /* y=25 */
    const CupGameObjectActivationServices services={arena,prepare,commit};
    CHECK(cup_u_publish_transform_hierarchy(&tree,1,CUP_NATIVE_TRANSFORM)
          && cup_u_publish_gameobject_active_self(owner,1)
          && cup_u_publish_transform_world_position(transform,CUP_NATIVE_TRANSFORM,original_world)
          && cup_u_bind_gameobject_activation(&services));
    CHECK(cup_rt_store_ref(actor,transform,CUP_NATIVE_TRANSFORM) && cup_rt_store_ref(actor+4,stats,0x02000ad3u)
          && cup_rt_store_ref(actor+8,effect,0x02000a09u));
    cup_aot_06004107(actor);
    CHECK(completed==1 && word(effect)==1 && word(effect+4)==0x44802000u); /* y=1025 */
    unsigned char *before=(unsigned char *)(uintptr_t)word(effect+8);
    unsigned char *after=(unsigned char *)(uintptr_t)word(effect+12);
    CHECK(before && after && before!=after && cup_player_revive_delegate_validate(before)
          && cup_player_revive_delegate_validate(after));
    return 0;
}
