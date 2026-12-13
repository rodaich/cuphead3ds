#include <3ds/types.h>
#include <3ds/services/apt.h>
#include <3ds/services/gspgpu.h>
#include "cuphead_object_arena.h"
#include "cuphead_first_awake.h"
#include "cuphead_original_startup_3ds.h"

int main(void)
{
    if (!cup_original_startup_open()) return 1;

    Cup3dsHidSession hid={0};
    uint32_t frame=0;
    int result=0;
    while (aptMainLoop()) {
        uint32_t generation=cup_rt_generation(),rate;
        if (!cup_u_first_awake_read_frame_rate(&rate) || rate!=60u) {
            result=1;
            break;
        }
        if (hid.owner && hid.generation!=generation && !cup_3ds_hid_close(&hid)) {
            result=1;
            break;
        }
        if ((!hid.owner && !cup_3ds_hid_open(&hid,generation)) || frame==UINT32_MAX) {
            result=1;
            break;
        }
        Cup3dsHidSample sample;
        if (!cup_3ds_hid_poll(&hid,++frame,&sample)) {
            result=1;
            break;
        }
        int step=cup_original_startup_tick(&sample);
        if (step==CUP_STARTUP_FRAME_EXIT) break;
        if (step!=CUP_STARTUP_FRAME_CONTINUE || cup_original_loader_step()!=1) {
            result=1;
            break;
        }
        gspWaitForVBlank();
    }
    if (hid.owner && !cup_3ds_hid_close(&hid)) result=1;
    cup_original_startup_close();
    return result;
}
