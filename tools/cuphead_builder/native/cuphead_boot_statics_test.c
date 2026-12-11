#include "cuphead_boot_statics.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

#define BOOT_TYPE 0x020003edu
#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
extern unsigned char *cup_aot_06000d90(void);
extern void cup_aot_06000d91(unsigned char *);
static _Alignas(8) unsigned char arena[3072],next[3072];

int main(void)
{
    unsigned char *from_slot=0;
    CHECK(!cup_u_boot_read_current(&from_slot));
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    CHECK(cup_aot_06000d90()==0);
    unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *boot=cup_rt_new(BOOT_TYPE,4);
    unsigned char *decoy=cup_rt_new(BOOT_TYPE+1,4);
    CHECK(owner && boot && decoy && cup_u_register(owner,owner) &&
          cup_u_register(decoy,owner) && !cup_u_boot_store_current(decoy) &&
          !cup_u_boot_store_current(boot) && cup_u_register(boot,owner));
    cup_aot_06000d91(boot);
    CHECK(cup_aot_06000d90()==boot && cup_u_finalize_destroy(owner) &&
          cup_aot_06000d90()==boot && cup_u_equal(cup_aot_06000d90(),0));
    cup_aot_06000d91(0);
    CHECK(cup_aot_06000d90()==0);
    uint32_t flag=77;
    CHECK(cup_u_boot_read_flag(0x04001708u,&flag) && !flag &&
          !cup_u_boot_store_flag(0x8c88du,0) && !cup_u_boot_store_flag(0x8c898u,1) &&
          cup_u_boot_store_flag(0x8c8aau,1) && cup_u_boot_read_flag(0x04001708u,&flag) && flag);
    CHECK(cup_u_boot_store_flag(0x8c898u,0) && cup_u_boot_read_flag(0x04001708u,&flag) && !flag);
    CHECK(cup_u_boot_store_flag(0x8c91cu,1) && cup_u_boot_read_flag(0x04001709u,&flag) && flag);
    CHECK(cup_rt_bind_arena(next,sizeof next) && cup_aot_06000d90()==0 &&
          cup_u_boot_read_flag(0x04001709u,&flag) && !flag && !cup_u_boot_store_current(boot));
    return 0;
}
