#include "cuphead_device_boot_clock_3ds.h"
#include "cuphead_object_arena.h"
#include <3ds/os.h>

static int same_frame(const CupDeviceBootClock3ds *clock,uint32_t epoch,uint32_t frame,
                      CupDeviceBootFrameTiming *sample)
{
    const CupOriginalDeviceBoot *boot=clock->boot;
    return boot->timing_epoch==epoch && boot->session.phase==CUP_ORIGINAL_BOOT_OPENING &&
        cup_original_device_boot_read_frame_timing(boot,clock->generation,frame,sample)==1 &&
        sample->elapsed_ticks<=sample->system_tick;
}

static int delta_time(void *opaque,uint32_t *out)
{
    CupDeviceBootClock3ds *clock=opaque;
    if (!clock || clock->owner!=clock || clock->busy || !out ||
        clock->generation!=cup_rt_generation()) return 0;
    const uint32_t frame=clock->boot->timing_frame,epoch=clock->boot->timing_epoch;
    CupDeviceBootFrameTiming before,after;
    if (!epoch || !frame || frame<clock->frame ||
        !same_frame(clock,epoch,frame,&before)) return 0;
    if (frame==clock->frame) {
        if (epoch!=clock->epoch) return 0;
        *out=clock->scaled;
        return 1;
    }

    /* libctru defines this as the svcGetSystemTick rate, even when the
     * New 3DS CPU is running faster. Use the existing sampled delta; no
     * second syscall, nominal VBlank interval, or wall-clock comparison. */
    const union { float f; uint32_t u; } unscaled={
        .f=(float)((double)before.elapsed_ticks/(double)SYSCLOCK_ARM11)
    };
    uint32_t value=UINT32_MAX;
    clock->busy=1;
    const int ok=clock->policy(clock->context,clock->generation,epoch,frame,unscaled.u,&value);
    clock->busy=0;
    if (ok!=1 || (value&UINT32_C(0x7fffffff))>UINT32_C(0x7f7fffff) ||
        value>UINT32_C(0x80000000) || clock->generation!=cup_rt_generation() ||
        !same_frame(clock,epoch,frame,&after) || after.system_tick!=before.system_tick ||
        after.elapsed_ticks!=before.elapsed_ticks) return 0;
    clock->frame=frame;
    clock->epoch=epoch;
    clock->scaled=value;
    *out=value;
    return 1;
}

int cup_device_boot_clock_3ds_bind(CupDeviceBootClock3ds *clock,const CupOriginalDeviceBoot *boot,
    uint32_t generation,CupBootFrameTimePolicy policy,void *context,CupStartFxAnimation *out)
{
    if (!clock || clock->owner || clock->generation || !boot || boot->owner || boot->attempted ||
        boot->generation || !generation || generation!=cup_rt_generation() || !policy ||
        !out || out->context || out->delta_time) return 0;
    *clock=(CupDeviceBootClock3ds){.owner=clock,.boot=boot,.policy=policy,
        .context=context,.generation=generation};
    *out=(CupStartFxAnimation){clock,delta_time};
    return 1;
}
