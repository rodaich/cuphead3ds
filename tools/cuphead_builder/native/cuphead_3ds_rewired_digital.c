#include "cuphead_3ds_rewired_digital.h"
#include "cuphead_object_arena.h"

static struct {
    const unsigned char *receiver;
    uint32_t generation,count;
    Cup3dsDigitalAction rows[CUP_REWIRED_BUTTON_MAX_ACTIONS];
} digital;

int cup_3ds_rewired_digital_bind(uint32_t generation,const CupRewiredButtonProfile *profile,
    const Cup3dsDigitalAction *map,uint32_t count)
{
    if (!generation || generation!=cup_rt_generation() || generation==digital.generation ||
        !profile || !profile->receiver || !profile->actions || !map ||
        !count || count>CUP_REWIRED_BUTTON_MAX_ACTIONS || count!=profile->count)
        return 0;
    for (uint32_t i=0;i<count;++i) {
        const uint32_t bit=map[i].physical_bit;
        if (map[i].action!=profile->actions[i] || !bit || (bit&(bit-1u)))
            return 0;
    }
    if (!cup_rewired_buttons_bind(generation,profile,1))
        return 0;
    for (uint32_t i=0;i<count;++i)
        digital.rows[i]=map[i];
    digital.receiver=profile->receiver;
    digital.count=count;
    digital.generation=generation;
    return 1;
}

int cup_3ds_rewired_digital_step(const Cup3dsHidSample *s,const CupRewiredButtonProfile *profile,
    const Cup3dsDigitalAction *map,uint32_t count,CupRewiredButtonFrameBody step,void *context)
{
    if (!s || !s->generation || s->generation!=cup_rt_generation() ||
        s->generation!=digital.generation ||
        !profile || profile->receiver!=digital.receiver || !profile->actions || !map || !step ||
        count!=digital.count || count!=profile->count ||
        (s->down&~s->held) || (s->up&s->held))
        return 0;
    CupRewiredButtonValue values[CUP_REWIRED_BUTTON_MAX_ACTIONS];
    for (uint32_t i=0;i<count;++i) {
        const uint32_t action=digital.rows[i].action, bit=digital.rows[i].physical_bit;
        if (action!=profile->actions[i] || action!=map[i].action || bit!=map[i].physical_bit)
            return 0;
        values[i].action=action;
        values[i].held=(s->held&bit)!=0;
        values[i].down=(s->down&bit)!=0;
        values[i].up=(s->up&bit)!=0;
    }
    const CupRewiredButtonSnapshot snapshot={profile->receiver,values,count};
    return cup_rewired_buttons_step(s->generation,s->frame,&snapshot,1,step,context);
}
