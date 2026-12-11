#include "cuphead_triggers_static.h"
#include "cuphead_object_arena.h"

#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
#define BOSSES 0x04004296u
#define HEALTH 0x04004297u
static _Alignas(8) unsigned char first[128], second[128], last[128];
extern void cup_aot_06003a6d(void);

static unsigned attempts, invalid;
static void incomplete(void)
{
    uint32_t word=21;
    ++attempts;
    invalid|=cup_u_triggers_ensure(incomplete);
    invalid|=cup_u_triggers_store(0x21043bu,9);
    invalid|=cup_u_triggers_finish();
    invalid|=!cup_u_triggers_store(0x210434u,10);
    invalid|=cup_u_triggers_read(BOSSES,&word) || word!=21;
}

static void run_original(void)
{
    ++attempts;
    cup_aot_06003a6d();
}

int main(void)
{
    uint32_t word=19;
    CHECK(!cup_u_triggers_ensure(run_original) && attempts==0);
    CHECK(!cup_u_triggers_read(HEALTH,&word) && word==19);
    CHECK(cup_rt_bind_arena(first,sizeof first));
    CHECK(!cup_u_triggers_read(HEALTH,&word) && word==19);
    CHECK(!cup_u_triggers_ensure(incomplete) && attempts==1 && !invalid);
    CHECK(!cup_u_triggers_ensure(run_original) && attempts==1);
    CHECK(cup_rt_bind_arena(second,sizeof second));
    CHECK(!cup_u_triggers_read(HEALTH,&word) && word==19);
    CHECK(cup_u_triggers_ensure(run_original) && attempts==2);
    CHECK(cup_u_triggers_ensure(run_original) && attempts==2);
    CHECK(cup_u_triggers_read(BOSSES,&word) && word==10);
    CHECK(cup_u_triggers_read(HEALTH,&word) && word==9);
    CHECK(!cup_u_triggers_store(0x21043bu,9));
    CHECK(cup_rt_bind_arena(last,sizeof last));
    CHECK(!cup_u_triggers_read(HEALTH,&word) && word==9);
    CHECK(cup_u_triggers_ensure(run_original) && attempts==3);
    CHECK(cup_u_triggers_read(HEALTH,&word) && word==9);
    return 0;
}
