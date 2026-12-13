#include "cuphead_start_wait_clock.h"
#include "cuphead_object_arena.h"

static double as_seconds(uint32_t bits)
{
    const union { uint32_t bits; float value; } word={.bits=bits};
    return word.value;
}

int cup_start_wait_for_seconds_bits(const unsigned char *wait,uint32_t *out)
{
    if (!out || !cup_rt_matches_payload(wait,CUP_START_WAIT_FOR_SECONDS,4u)) return 0;
    const uint32_t word=(uint32_t)wait[0]|(uint32_t)wait[1]<<8|
        (uint32_t)wait[2]<<16|(uint32_t)wait[3]<<24;
    if (word!=UINT32_C(0x3dcccccd)) return 0; /* Exact original boot call site. */
    *out=word;
    return 1;
}

int cup_start_wait_clock_begin(CupStartWaitClock *s,uint32_t frame,const unsigned char *object)
{
    const uint32_t generation=cup_rt_generation();
    uint32_t bits;
    if (!s || s->object || !generation || !frame ||
        !cup_start_wait_for_seconds_bits(object,&bits)) return 0;
    *s=(CupStartWaitClock){object,as_seconds(bits),generation,frame};
    return 1;
}

int cup_start_wait_clock_advance(CupStartWaitClock *s,uint32_t frame,const unsigned char *object,
                                 uint32_t delta,uint32_t *ready)
{
    uint32_t seconds;
    if (!s || !object || s->object!=object || !s->generation ||
        s->generation!=cup_rt_generation() || !frame || frame-1u!=s->last_frame ||
        !ready || !cup_start_wait_for_seconds_bits(object,&seconds) ||
        (delta&UINT32_C(0x7f800000))==UINT32_C(0x7f800000) || delta>UINT32_C(0x80000000))
        return 0;
    s->last_frame=frame;
    s->remaining-=as_seconds(delta);
    *ready=(uint32_t)(s->remaining<=0.0);
    if (*ready) *s=(CupStartWaitClock){0};
    return 1;
}
