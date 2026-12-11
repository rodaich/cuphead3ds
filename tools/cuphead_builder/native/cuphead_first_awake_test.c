#include "cuphead_first_awake.h"
#include "cuphead_object_arena.h"

int main(void)
{
    static _Alignas(8) unsigned char arena[128];
    uint32_t rate=37;
    if (cup_u_first_awake_request_frame_rate(60) || cup_u_first_awake_read_frame_rate(&rate) || rate!=37 ||
        !cup_rt_bind_arena(arena,sizeof arena) || cup_u_first_awake_request_frame_rate(30) ||
        cup_u_first_awake_read_frame_rate(&rate) || rate!=37 ||
        !cup_u_first_awake_request_frame_rate(60) || !cup_u_first_awake_read_frame_rate(&rate) || rate!=60 ||
        !cup_rt_bind_arena(arena,sizeof arena) || cup_u_first_awake_read_frame_rate(&rate))
        return 1;
    return 0;
}
