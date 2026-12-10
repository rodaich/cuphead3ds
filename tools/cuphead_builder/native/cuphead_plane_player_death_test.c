#include "cuphead_object_arena.h"
#include "cuphead_pause_state.h"
#include "cuphead_player_revive_delegate.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
static _Alignas(8) unsigned char arena[1024];
static unsigned unpause_entries;
extern void cup_aot_06004105(unsigned char *,uint32_t);
extern int cup_install_original_player_revive_targets(void);

void test_observe_unpause(void)
{
    ++unpause_entries; /* Only a test observer; no fake unpause side effects. */
}
static uint32_t word(const unsigned char *p)
{
    return p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
int main(void)
{
    CHECK(cup_rt_bind_arena(arena,sizeof arena) && cup_install_original_player_revive_targets());
    CHECK(cup_u_pause_state_publish_initialized(cup_rt_generation()));
    unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *transform=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    unsigned char *actor=cup_rt_new(0x02000a99u,12), *stats=cup_rt_new(0x02000ad3u,4);
    unsigned char *effect=cup_rt_new(0x02000a09u,16);
    CHECK(owner && transform && actor && stats && effect);
    CHECK(cup_u_register(owner,owner) && cup_u_register(transform,owner) && cup_u_register(actor,owner));
    const uint32_t world[]={0x3f800000u,0x41c80000u,0x40000000u}; /* world y = 25 */
    CHECK(cup_u_publish_gameobject_active_self(owner,1)
          && cup_u_publish_transform_world_position(transform,CUP_NATIVE_TRANSFORM,world));
    CHECK(cup_rt_store_ref(actor,transform,CUP_NATIVE_TRANSFORM) && cup_rt_store_ref(actor+4,stats,0x02000ad3u)
          && cup_rt_store_ref(actor+8,effect,0x02000a09u));
    for (unsigned paused=0;paused<2;++paused) {
        if (paused)
            CHECK(cup_u_pause_state_write(0x2109c9,1));
        effect[0]=7;
        cup_aot_06004105(actor,1);
        uint32_t active,state;
        CHECK(unpause_entries==paused && cup_u_pause_state_read(&state) && state==paused);
        CHECK(word(effect)==1 && word(effect+4)==0x41c80000u);
        CHECK(cup_u_read_gameobject_active_self(owner,&active) && active==1);
        unsigned char *pre=(unsigned char *)(uintptr_t)word(effect+8);
        unsigned char *revive=(unsigned char *)(uintptr_t)word(effect+12);
        CHECK(pre && revive && pre!=revive && cup_player_revive_delegate_validate(pre)
              && cup_player_revive_delegate_validate(revive));
    }
    return 0;
}
