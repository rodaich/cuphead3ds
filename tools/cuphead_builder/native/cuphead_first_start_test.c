#include "cuphead_first_start.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

static _Alignas(8) unsigned char arena[2048];
static CupFirstStart state;
static unsigned char *receiver,*iterator,*nested;
static unsigned calls, mode;

static int move(void *ctx,unsigned char *it,uint32_t *more,unsigned char **current)
{
    if (ctx!=&state || it!=iterator ||
        cup_first_start_tick(&state,99)!=CUP_FIRST_START_REJECT ||
        cup_first_start(&state,99,receiver,it,move,ctx)!=CUP_FIRST_START_REJECT)
        return 0;
    calls++;
    if (mode==3) return 0;
    *more=(calls<3 || mode);
    if (calls>=3 && mode==1) *current=nested;
    if (mode!=2 && !(calls>=3 && mode==1)) *current=0;
    return 1;
}

static unsigned polls;
static int poll(void *ctx,uint32_t frame,const unsigned char *child,uint32_t *ready)
{
    if (ctx!=&state || child!=nested ||
        cup_first_start_poll_handoff(&state,frame,poll,ctx)!=CUP_FIRST_START_REJECT ||
        cup_first_start_tick(&state,frame)!=CUP_FIRST_START_REJECT ||
        calls!=3 || (frame!=4u && frame!=8u)) return 0;
    ++polls;
    *ready=(frame==8u);
    if (*ready) mode=0;
    return 1;
}

static int boot(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 0;
    unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    receiver=cup_rt_new(CUP_FIRST_START_RECEIVER,4);
    iterator=cup_rt_new(CUP_FIRST_START_ITERATOR,4);
    nested=cup_rt_new(0x020003ed,4);
    calls=0;
    state.state=0;
    return owner && receiver && iterator && nested &&
        cup_u_register(owner,owner) && cup_u_register(receiver,owner);
}

int main(void)
{
    unsigned char *seen=0;
    if (!boot()) return 1;
    if (cup_first_start(&state,13,receiver,nested,move,&state)!=CUP_FIRST_START_REJECT ||
        cup_first_start(&state,13,receiver,iterator,move,&state)!=CUP_FIRST_START_WAIT || calls!=1)
        return 2;
    if (cup_first_start_tick(&state,12)!=CUP_FIRST_START_REJECT ||
        cup_first_start_tick(&state,13)!=CUP_FIRST_START_WAIT || calls!=1 ||
        cup_first_start_tick(&state,14)!=CUP_FIRST_START_WAIT || calls!=2 ||
        cup_first_start_tick(&state,20)!=CUP_FIRST_START_DONE || calls!=3 ||
        cup_first_start_tick(&state,21)!=CUP_FIRST_START_DONE || calls!=3)
        return 3;
    if (!boot()) return 4;
    mode=1;
    if (cup_first_start(&state,1,receiver,iterator,move,&state)!=CUP_FIRST_START_WAIT ||
        cup_first_start_tick(&state,2)!=CUP_FIRST_START_WAIT ||
        cup_first_start_tick(&state,3)!=CUP_FIRST_START_HANDOFF ||
        !cup_first_start_yielded(&state,&seen) || seen!=nested ||
        cup_first_start_tick(&state,25)!=CUP_FIRST_START_HANDOFF || calls!=3)
        return 5;
    if (cup_first_start_poll_handoff(&state,2,poll,&state)!=CUP_FIRST_START_REJECT ||
        cup_first_start_poll_handoff(&state,3,poll,&state)!=CUP_FIRST_START_HANDOFF || polls ||
        cup_first_start_poll_handoff(&state,4,poll,&state)!=CUP_FIRST_START_HANDOFF || polls!=1u ||
        cup_first_start_poll_handoff(&state,4,poll,&state)!=CUP_FIRST_START_HANDOFF || polls!=1u ||
        !cup_first_start_yielded(&state,&seen) || seen!=nested ||
        cup_first_start_poll_handoff(&state,8,poll,&state)!=CUP_FIRST_START_DONE ||
        polls!=2u || calls!=4u ||
        cup_first_start_yielded(&state,&seen) || cup_first_start_tick(&state,8)!=CUP_FIRST_START_DONE)
        return 11;
    if (!boot()) return 12;
    mode=1;
    if (cup_first_start(&state,20,receiver,iterator,move,&state)!=CUP_FIRST_START_WAIT ||
        cup_first_start_tick(&state,21)!=CUP_FIRST_START_WAIT ||
        cup_first_start_tick(&state,22)!=CUP_FIRST_START_HANDOFF ||
        !cup_first_start_yielded(&state,&seen) || seen!=nested ||
        !cup_rt_bind_arena(arena,sizeof arena) ||
        cup_first_start_yielded(&state,&seen) || seen!=nested ||
        cup_first_start_poll_handoff(&state,26,poll,&state)!=CUP_FIRST_START_FAIL || calls!=3)
        return 6;
    if (!boot()) return 7;
    mode=2;
    if (cup_first_start(&state,1,receiver,iterator,move,&state)!=CUP_FIRST_START_FAIL ||
        cup_first_start_tick(&state,2)!=CUP_FIRST_START_FAIL || calls!=1)
        return 8;
    if (!boot()) return 9;
    mode=3;
    if (cup_first_start(&state,1,receiver,iterator,move,&state)!=CUP_FIRST_START_FAIL || calls!=1)
        return 10;
    return 0;
}
