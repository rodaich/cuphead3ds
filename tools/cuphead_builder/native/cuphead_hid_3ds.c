#include "cuphead_hid_3ds.h"
#include "cuphead_object_arena.h"
#include <3ds/types.h>
#include <3ds/result.h>
#include <3ds/services/hid.h>
#include <3ds/svc.h>

/* See the libctru HID service contract for scan, edge and Circle Pad APIs.
 * Never call hidKeysDownRepeat from the original non-repeat input path. */
static Cup3dsHidSession *current;

int cup_3ds_hid_open(Cup3dsHidSession *s,uint32_t generation)
{
    if (!s || s->owner || current || !generation || generation!=cup_rt_generation() ||
        R_FAILED(hidInit()))
        return 0;
    s->owner=s;s->generation=generation;s->has_frame=0;
    s->last_tick=svcGetSystemTick();
    current=s;
    return 1;
}

int cup_3ds_hid_poll(Cup3dsHidSession *s,uint32_t frame,Cup3dsHidSample *out)
{
    if (!s || s!=current || s->owner!=s || !out || cup_rt_generation()!=s->generation ||
        (s->has_frame && frame<s->sample.frame))
        return 0;
    if (!s->has_frame || frame>s->sample.frame) {
        const uint64_t tick=svcGetSystemTick();
        if (tick<s->last_tick) return 0;
        circlePosition axis;
        hidScanInput();
        s->sample.held=hidKeysHeld();s->sample.down=hidKeysDown();s->sample.up=hidKeysUp();
        hidCircleRead(&axis);
        s->sample.circle_x=axis.dx;s->sample.circle_y=axis.dy;
        s->sample.frame=frame;s->sample.generation=s->generation;
        s->sample.system_tick=tick;
        s->sample.elapsed_ticks=tick-s->last_tick;
        s->last_tick=tick;
        s->has_frame=1;
    }
    out->generation=s->sample.generation;out->frame=s->sample.frame;
    out->held=s->sample.held;out->down=s->sample.down;out->up=s->sample.up;
    out->circle_x=s->sample.circle_x;out->circle_y=s->sample.circle_y;
    out->system_tick=s->sample.system_tick;out->elapsed_ticks=s->sample.elapsed_ticks;
    return 1;
}

int cup_3ds_hid_close(Cup3dsHidSession *s)
{
    /* The owner may release its SDK reference after the scene generation
     * retires. It may not sample again without opening the new generation. */
    if (!s || s!=current || s->owner!=s)
        return 0;
    hidExit();
    current=0;s->owner=0;s->generation=0;s->has_frame=0;s->last_tick=0;
    return 1;
}
