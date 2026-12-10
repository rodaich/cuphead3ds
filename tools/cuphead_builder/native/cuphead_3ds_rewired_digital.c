#include "cuphead_3ds_rewired_digital.h"
#include "cuphead_object_arena.h"

int cup_3ds_rewired_digital_step(const Cup3dsHidSample *s,const CupRewiredButtonProfile *profile,
    const Cup3dsDigitalAction *map,uint32_t count,CupRewiredButtonFrameBody step,void *context)
{
    if (!s || !s->generation || s->generation!=cup_rt_generation() ||
        !profile || !profile->receiver || !profile->actions || !map || !step ||
        !count || count>CUP_REWIRED_BUTTON_MAX_ACTIONS || count!=profile->count ||
        (s->down&~s->held) || (s->up&s->held))
        return 0;
    CupRewiredButtonValue values[CUP_REWIRED_BUTTON_MAX_ACTIONS];
    for (uint32_t i=0;i<count;++i) {
        const uint32_t action=map[i].action, bit=map[i].physical_bit;
        if (action!=profile->actions[i] || (i && action<=map[i-1].action) ||
            !bit || (bit&(bit-1u)))
            return 0;
        values[i].action=action;
        values[i].held=(s->held&bit)!=0;
        values[i].down=(s->down&bit)!=0;
        values[i].up=(s->up&bit)!=0;
    }
    const CupRewiredButtonSnapshot snapshot={profile->receiver,values,count};
    return cup_rewired_buttons_step(s->generation,s->frame,&snapshot,1,step,context);
}
