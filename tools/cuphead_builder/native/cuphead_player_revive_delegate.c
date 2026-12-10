#include "cuphead_player_revive_delegate.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"

_Static_assert(sizeof(CupReviveVector3)==12 && _Alignof(CupReviveVector3)==4,"original Vector3 ABI");

enum { ROWS=6 };
static uint32_t generation;
static CupPlayerReviveTarget linked[ROWS];

static int original_receiver(uint32_t tag)
{
    return tag==0x020009ddu || tag==0x02000a1du || tag==0x02000a99u;
}

int cup_player_revive_bind_targets(const CupPlayerReviveTarget *rows,uint32_t count)
{
    const uint32_t current=cup_rt_generation();
    if (!current || current==generation || !rows || count!=ROWS)
        return 0;
    for (uint32_t i=0;i<ROWS;++i) {
        const CupPlayerReviveTarget *p=&rows[i];
        if ((p->slot!=CUP_REVIVE_PRE_SLOT && p->slot!=CUP_REVIVE_MAIN_SLOT) ||
            !original_receiver(p->receiver_tag) || (p->method&0xff000000u)!=0x06000000u ||
            !(p->method&0x00ffffffu) || !p->thunk)
            return 0;
        for (uint32_t j=0;j<i;++j) {
            const CupPlayerReviveTarget *q=&rows[j];
            if ((p->slot==q->slot && p->receiver_tag==q->receiver_tag) ||
                (p->slot!=q->slot && p->method==q->method) ||
                (p->method==q->method)!=(p->thunk==q->thunk))
                return 0;
        }
    }
    for (uint32_t i=0;i<ROWS;++i)
        linked[i]=rows[i];
    generation=current;
    return 1;
}

static uint32_t known_receiver(unsigned char *receiver)
{
    if (!generation || generation!=cup_rt_generation())
        return 0;
    const uint32_t tag=cup_rt_typeof(receiver);
    return original_receiver(tag) && cup_u_is_known_component(receiver,tag) ? tag : 0;
}

static const CupPlayerReviveTarget *target_for(uint32_t slot,unsigned char *receiver)
{
    const uint32_t tag=known_receiver(receiver);
    if (tag)
        for (uint32_t i=0;i<ROWS;++i)
            if (linked[i].slot==slot && linked[i].receiver_tag==tag)
                return &linked[i];
    return 0;
}

int cup_player_revive_resolve(uint32_t slot,unsigned char *receiver,CupPlayerReviveBinding *out)
{
    const CupPlayerReviveTarget *row=target_for(slot,receiver);
    if (!row || !out)
        return 0;
    *out=(CupPlayerReviveBinding){receiver,generation,slot,row->method};
    return 1;
}

unsigned char *cup_player_revive_delegate_new(unsigned char *receiver,const CupPlayerReviveBinding *binding)
{
    if (!binding || binding->receiver!=receiver || binding->generation!=generation)
        return 0;
    const CupPlayerReviveTarget *row=target_for(binding->slot,receiver);
    return row && row->method==binding->method ? cup_delegate_bind_revive_vec3(receiver,row->method) : 0;
}

static int dispatch(unsigned char *receiver,uint32_t method,void *context,int invoke)
{
    const uint32_t tag=known_receiver(receiver);
    if (tag)
        for (uint32_t i=0;i<ROWS;++i) {
            const CupPlayerReviveTarget *row=&linked[i];
            if (row->receiver_tag==tag && row->method==method) {
                if (invoke)
                    row->thunk(receiver,*(const CupReviveVector3 *)context);
                return 1;
            }
        }
    return 0;
}

int cup_player_revive_delegate_validate(unsigned char *snapshot)
{
    return cup_delegate_visit_revive_vec3(snapshot,dispatch,0,0);
}

int cup_player_revive_delegate_invoke(unsigned char *snapshot,CupReviveVector3 position)
{
    return cup_delegate_visit_revive_vec3(snapshot,dispatch,&position,1);
}
