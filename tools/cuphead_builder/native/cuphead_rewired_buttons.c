#include "cuphead_rewired_buttons.h"
#include "cuphead_object_arena.h"

typedef struct {
    const unsigned char *receiver;
    uint32_t count;
    uint32_t actions[CUP_REWIRED_BUTTON_MAX_ACTIONS];
    uint8_t values[CUP_REWIRED_BUTTON_MAX_ACTIONS][3];
} Receiver;

static struct {
    uint32_t generation, count, last_frame;
    int has_frame, active, fault;
    Receiver receivers[CUP_REWIRED_BUTTON_MAX_RECEIVERS];
} state;

static int live_receiver(const unsigned char *receiver)
{
    return receiver && cup_rt_typeof(receiver)==CUP_REWIRED_PLAYER_TAG;
}

static int live(uint32_t generation)
{
    return generation && generation==state.generation && generation==cup_rt_generation();
}

int cup_rewired_buttons_bind(uint32_t generation,const CupRewiredButtonProfile *profiles,uint32_t count)
{
    if (state.active) {
        state.fault=1;
        return 0;
    }
    if (!generation || generation!=cup_rt_generation() || generation==state.generation ||
        !profiles || !count || count>CUP_REWIRED_BUTTON_MAX_RECEIVERS)
        return 0;
    for (uint32_t i=0; i<count; ++i) {
        const CupRewiredButtonProfile *p=&profiles[i];
        if (!live_receiver(p->receiver) || !p->actions || !p->count ||
            p->count>CUP_REWIRED_BUTTON_MAX_ACTIONS)
            return 0;
        for (uint32_t j=0; j<i; ++j)
            if (profiles[j].receiver==p->receiver)
                return 0;
        for (uint32_t j=1; j<p->count; ++j)
            if (p->actions[j-1]>=p->actions[j])
                return 0;
    }
    for (uint32_t i=0; i<count; ++i) {
        Receiver *r=&state.receivers[i];
        r->receiver=profiles[i].receiver;
        r->count=profiles[i].count;
        for (uint32_t j=0; j<r->count; ++j)
            r->actions[j]=profiles[i].actions[j];
    }
    state.generation=generation;
    state.count=count;
    state.has_frame=0;
    return 1;
}

int cup_rt_rewired_get_button(const unsigned char *receiver,uint32_t action,uint32_t query,uint32_t *button)
{
    if (!state.active)
        return 0;
    if (!state.fault && button && live(state.generation) && query<=CUP_REWIRED_BUTTON_UP &&
        live_receiver(receiver)) {
        for (uint32_t i=0; i<state.count; ++i) {
            const Receiver *r=&state.receivers[i];
            if (r->receiver!=receiver)
                continue;
            uint32_t lo=0,hi=r->count;
            while (lo<hi) {
                const uint32_t k=lo+(hi-lo)/2u;
                if (r->actions[k]==action) {
                    *button=r->values[k][query];
                    return 1;
                }
                if (r->actions[k]<action)
                    lo=k+1u;
                else
                    hi=k;
            }
            break;
        }
    }
    state.fault=1;
    return 0;
}

int cup_rewired_buttons_step(uint32_t generation,uint32_t frame,
    const CupRewiredButtonSnapshot *snapshot,uint32_t count,CupRewiredButtonFrameBody body,void *context)
{
    if (state.active) {
        state.fault=1;
        return 0;
    }
    if (!live(generation) || !body || !snapshot || count!=state.count ||
        (state.has_frame && frame<=state.last_frame))
        return 0;
    for (uint32_t i=0; i<count; ++i) {
        const Receiver *r=&state.receivers[i];
        const CupRewiredButtonSnapshot *s=&snapshot[i];
        if (s->receiver!=r->receiver || !live_receiver(s->receiver) || !s->values || s->count!=r->count)
            return 0;
        for (uint32_t j=0; j<r->count; ++j) {
            const CupRewiredButtonValue *v=&s->values[j];
            if (v->action!=r->actions[j] || v->held>1u || v->down>1u || v->up>1u)
                return 0;
        }
    }
    for (uint32_t i=0; i<count; ++i) {
        Receiver *r=&state.receivers[i];
        for (uint32_t j=0; j<r->count; ++j) {
            const CupRewiredButtonValue *v=&snapshot[i].values[j];
            r->values[j][0]=(uint8_t)v->held;
            r->values[j][1]=(uint8_t)v->down;
            r->values[j][2]=(uint8_t)v->up;
        }
    }
    state.last_frame=frame;
    state.has_frame=1;
    state.fault=0;
    state.active=1;
    const int ok=body(context,frame);
    state.active=0;
    return ok==1 && !state.fault && live(generation);
}
