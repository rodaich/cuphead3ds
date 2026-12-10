#include "cuphead_pause_state.h"
#include "cuphead_object_arena.h"

#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
static _Alignas(8) unsigned char arena[128], arena2[128];
extern void cup_aot_06003ae6(void);

int main(void)
{
    uint32_t observed=7;
    CHECK(!cup_u_pause_state_read(&observed) && observed==7);
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    const uint32_t g=cup_rt_generation();
    CHECK(!cup_u_pause_state_read(&observed) && observed==7 &&
          !cup_u_pause_state_write(0x2109c9,1) && !cup_u_pause_state_publish_initialized(g+1));
    /* Explicit fixture handoff simulates the successfully completed real
     * .cctor. A fresh arena or reading is not enough to establish it. */
    CHECK(cup_u_pause_state_publish_initialized(g) && cup_u_pause_state_read(&observed) && observed==0);
    CHECK(!cup_u_pause_state_write(0x2109c9,0) && !cup_u_pause_state_write(0x210a54,1) &&
          !cup_u_pause_state_write(0x21d157,1) && cup_u_pause_state_write(0x2109c9,1));
    CHECK(!cup_u_pause_state_publish_initialized(g) && cup_u_pause_state_read(&observed) && observed==1);
    cup_aot_06003ae6();
    CHECK(cup_u_pause_state_read(&observed) && observed==0 && cup_u_pause_state_write(0x2109c9,1));
    CHECK(cup_u_pause_state_write(0x210a54,0) && cup_u_pause_state_read(&observed) && observed==0);
    CHECK(cup_rt_bind_arena(arena2,sizeof arena2));
    observed=7;
    CHECK(!cup_u_pause_state_read(&observed) && observed==7 && !cup_u_pause_state_publish_initialized(g) &&
          !cup_u_pause_state_write(0x21098c,0));
    CHECK(cup_u_pause_state_publish_initialized(cup_rt_generation()) && cup_u_pause_state_read(&observed)
          && observed==0);
    return 0;
}
