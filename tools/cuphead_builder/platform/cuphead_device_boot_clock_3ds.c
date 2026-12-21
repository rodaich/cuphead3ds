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

__attribute__((noinline))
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

int cup_device_opening_clock_3ds_mount(CupDeviceOpeningClock3ds *m,const CupOriginalDeviceBoot *boot,
    CupOriginalDeviceBootServices *services,uint32_t g,CupBootTimeReadEffective effective,void *context)
{
    if (!m || m->owner || m->boot || m->services || m->policy.owner || m->clock.owner ||
        !boot || boot->owner || boot->attempted || boot->generation ||
        !services || services->pipeline.boot.clock.context || services->pipeline.boot.clock.delta_time ||
        !cup_boot_time_policy_bind(&m->policy,g,effective,context))
        return 0;
    CupStartFxAnimation staged={0};
    if (!cup_device_boot_clock_3ds_bind(&m->clock,boot,g,cup_boot_time_policy_sample,&m->policy,&staged)) {
        m->policy=(CupBootTimePolicy){0};
        return 0;
    }
    m->boot=boot;
    m->services=services;
    m->owner=m;
    services->pipeline.boot.clock=staged;
    return 1;
}

int cup_device_opening_clock_3ds_unmount(CupDeviceOpeningClock3ds *m)
{
    if (!m) return 0;
    if (!m->owner) return !m->boot && !m->services && !m->clock.owner && !m->policy.owner;
    if (m->owner!=m || !m->boot || !m->services ||
        m->policy.owner!=&m->policy || m->clock.owner!=&m->clock ||
        m->policy.busy || m->clock.busy || m->clock.generation!=cup_rt_generation() ||
        m->boot->input_scope_busy || m->boot->session.busy ||
        m->services->pipeline.boot.clock.context!=&m->clock ||
        m->services->pipeline.boot.clock.delta_time!=delta_time)
        return 0;
    m->services->pipeline.boot.clock=(CupStartFxAnimation){0};
    *m=(CupDeviceOpeningClock3ds){0};
    return 1;
}
