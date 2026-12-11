#include "cuphead_dlc_statics.h"
#include "cuphead_object_arena.h"

extern int check_all_strings(void);
extern void cup_aot_06003a6c(void);
static _Alignas(8) unsigned char arena[8192], next[8192];
static unsigned runs;
static void run(void)
{
    ++runs;
    cup_aot_06003a6c();
}

int main(void)
{
    unsigned char *string=0;
    if (cup_u_dlc_read(0x04004291u,&string) || !cup_rt_bind_arena(arena,sizeof arena) ||
        cup_u_dlc_finish() || !cup_u_dlc_ensure(run) || !cup_u_dlc_ensure(run) ||
        runs!=1u || !check_all_strings() || cup_u_dlc_store(0x04004291u,string))
        return 1;
    if (!cup_rt_bind_arena(next,sizeof next) || cup_u_dlc_read(0x04004291u,&string) ||
        !cup_u_dlc_ensure(run) || runs!=2u || !check_all_strings())
        return 2;
    return 0;
}
