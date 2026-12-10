#include "cuphead_hid_3ds.h"
#include "cuphead_object_arena.h"
#include <3ds/types.h>
#include <3ds/services/hid.h>

static _Alignas(8) unsigned char main_arena[1024],second_arena[1024];
static uint32_t scans,opens,closes;
static int failing;
Result hidInit(void) { ++opens; return failing ? -1 : 0; }
void hidExit(void) { ++closes; }
void hidScanInput(void) { ++scans; }
u32 hidKeysHeld(void) { return scans==1 ? 0x0002u : 0x0010u; }
u32 hidKeysDown(void) { return scans==1 ? 0x0002u : 0x0010u; }
u32 hidKeysUp(void) { return scans==1 ? 0u : 0x0002u; }
void hidCircleRead(circlePosition *p) { p->dx=scans==1?-37:91; p->dy=scans==1?23:-111; }

int main(void)
{
    static Cup3dsHidSession s,other;
    Cup3dsHidSample frame;
    if (!cup_rt_bind_arena(main_arena,sizeof main_arena)) return 1;
    uint32_t gen=cup_rt_generation();
    failing=1;
    if (cup_3ds_hid_open(&s,gen) || s.owner || opens!=1) return 2;
    failing=0;
    if (cup_3ds_hid_open(&s,0) || !cup_3ds_hid_open(&s,gen) ||
        cup_3ds_hid_open(&other,gen) || opens!=2 || closes) return 3;
    if (!cup_3ds_hid_poll(&s,0,&frame) || frame.generation!=gen || frame.frame ||
        frame.held!=2 || frame.down!=2 || frame.up || frame.circle_x!=-37 || frame.circle_y!=23 ||
        !cup_3ds_hid_poll(&s,0,&frame) || scans!=1 || frame.down!=2) return 4;
    if (!cup_3ds_hid_poll(&s,2,&frame) || scans!=2 || frame.frame!=2 ||
        frame.down!=0x10 || frame.up!=2 || frame.circle_x!=91 || frame.circle_y!=-111 ||
        cup_3ds_hid_poll(&s,1,&frame) || frame.frame!=2 || scans!=2) return 5;
    if (!cup_rt_bind_arena(second_arena,sizeof second_arena) || cup_3ds_hid_poll(&s,3,&frame) ||
        scans!=2 || cup_3ds_hid_close(&other) || !cup_3ds_hid_close(&s) || closes!=1 ||
        !cup_3ds_hid_open(&s,cup_rt_generation()) || !cup_3ds_hid_close(&s) ||
        opens!=3 || closes!=2) return 6;
    return 0;
}
