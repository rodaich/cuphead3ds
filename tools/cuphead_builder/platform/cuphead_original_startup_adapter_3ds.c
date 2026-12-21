#include "cuphead_original_startup_provider_3ds.h"
#include "cuphead_object_arena.h"

enum { FRESH, OPENING, READY, TICKING, NEEDS_LOAD, LOADING, FAILED, CLOSING, DRAIN_PENDING, CLOSED };
static CupOriginalDeviceBoot boot;
static CupOriginalDeviceBootServices services;
static uint32_t state, generation, frame;
static CupDeviceTitleAudio admitted_audio;

static int live(void)
{
    return generation && generation==cup_rt_generation() && boot.owner==&boot &&
        boot.generation==generation && !boot.session.failed;
}

static int end(void)
{
    state=CLOSING;
    /* Only retire the service adopted by a successfully opened boot.
       The provider owns cleanup of partially initialized services. */
    if (admitted_audio.retire) {
        if (admitted_audio.retire(admitted_audio.context)!=1) {
            state=DRAIN_PENDING;
            return 0;
        }
        admitted_audio=(CupDeviceTitleAudio){0};
    }
    const int finished=cup_original_startup_provider_release(&boot,&services)==1;
    state=finished?CLOSED:DRAIN_PENDING;
    return finished;
}

int cup_original_startup_open(void)
{
    if (state!=FRESH) return 0;
    state=OPENING;
    const uint32_t previous=cup_rt_generation();
    if (cup_original_startup_provider_prepare(&boot,&services)!=1) {
        end();
        return 0;
    }
    generation=cup_rt_generation();
    if (!generation || generation==previous ||
        cup_original_device_boot_open(&boot,&services)!=1 || !live() ||
        boot.session.phase!=CUP_ORIGINAL_BOOT_OPENING || boot.session.frame) {
        end();
        return 0;
    }
    admitted_audio=boot.title_audio;
    state=READY;
    return 1;
}

int cup_original_startup_tick(const Cup3dsHidSample *sample)
{
    if (state!=READY || !sample || !live() || sample->generation!=generation ||
        frame==UINT32_MAX || sample->frame!=frame+1u || boot.session.frame!=frame)
        return CUP_STARTUP_FRAME_ERROR;
    const uint32_t next=sample->frame;
    state=TICKING;
    if (cup_original_device_boot_tick(&boot,sample)!=1 || !live() ||
        boot.session.frame!=next) {
        state=FAILED;
        return CUP_STARTUP_FRAME_ERROR;
    }
    frame=next;
    state=NEEDS_LOAD;
    return CUP_STARTUP_FRAME_CONTINUE;
}

int cup_original_loader_step(void)
{
    if (state!=NEEDS_LOAD || !live() || boot.session.frame!=frame) return 0;
    state=LOADING;
    if (cup_original_device_boot_load(&boot)!=1 || !live() || boot.session.frame!=frame) {
        state=FAILED;
        return 0;
    }
    state=READY;
    return 1;
}

int cup_original_startup_close(void)
{
    if (state==READY || state==NEEDS_LOAD || state==FAILED || state==DRAIN_PENDING)
        return end();
    return state==FRESH || state==CLOSED;
}
