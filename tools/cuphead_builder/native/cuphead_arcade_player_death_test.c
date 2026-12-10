#include "cuphead_object_arena.h"
#include "cuphead_player_revive_delegate.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
static _Alignas(8) unsigned char arena[1024];
extern void cup_aot_06003b90(unsigned char *,uint32_t);
extern int cup_install_original_player_revive_targets(void);

static uint32_t word(const unsigned char *p)
{
    return p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
int main(void)
{
    CHECK(cup_rt_bind_arena(arena,sizeof arena) && cup_install_original_player_revive_targets());
    unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *transform=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    unsigned char *actor=cup_rt_new(0x020009ddu,16), *stats=cup_rt_new(0x02000ad3u,4);
    unsigned char *effect=cup_rt_new(0x02000a09u,16);
    CHECK(owner && transform && actor && stats && effect);
    CHECK(cup_u_register(owner,owner) && cup_u_register(transform,owner) && cup_u_register(actor,owner));
    const uint32_t original_world[]={0x3f800000u,0x41c80000u,0x40000000u}; /* y=25 */
    CHECK(cup_u_publish_gameobject_active_self(owner,1)
          && cup_u_publish_transform_world_position(transform,CUP_NATIVE_TRANSFORM,original_world));
    CHECK(cup_rt_store_ref(actor,transform,CUP_NATIVE_TRANSFORM) && cup_rt_store_ref(actor+4,stats,0x02000ad3u)
          && cup_rt_store_ref(actor+8,effect,0x02000a09u));
    effect[0]=77;
    actor[12]=88;
    cup_aot_06003b90(actor,1); /* This method forwards its own original get_id, 0 in fixture. */
    uint32_t active;
    CHECK(word(effect)==0 && word(effect+4)==0x41c80000u && word(actor+12)==0);
    CHECK(cup_u_read_gameobject_active_self(owner,&active) && active==1);
    unsigned char *pre=(unsigned char *)(uintptr_t)word(effect+8);
    unsigned char *revive=(unsigned char *)(uintptr_t)word(effect+12);
    CHECK(pre && revive && pre!=revive && cup_player_revive_delegate_validate(pre)
          && cup_player_revive_delegate_validate(revive));
    return 0;
}
