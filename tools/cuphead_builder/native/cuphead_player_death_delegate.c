#include "cuphead_player_death_delegate.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"

enum { TARGET_COUNT=3 };
static uint32_t generation;
static CupPlayerDeathTarget linked[TARGET_COUNT];

static int original_receiver(uint32_t tag)
{
    return tag==0x020009ddu || tag==0x02000a1du || tag==0x02000a99u;
}

int cup_player_death_bind_targets(const CupPlayerDeathTarget *targets,uint32_t count)
{
    const uint32_t current=cup_rt_generation();
    if (!current || current==generation || !targets || count!=TARGET_COUNT)
        return 0;
    for(uint32_t i=0;i<count;++i) {
        const CupPlayerDeathTarget *p=&targets[i];
        if(!original_receiver(p->receiver_tag) || (p->method & 0xff000000u)!=0x06000000u ||
           !(p->method & 0x00ffffffu) || !p->thunk)
            return 0;
        for(uint32_t j=0;j<i;++j)
            if(targets[j].receiver_tag==p->receiver_tag ||
               (targets[j].method==p->method)!=(targets[j].thunk==p->thunk))
                return 0;
    }
    for(uint32_t i=0;i<count;++i)
        linked[i]=targets[i];
    generation=current;
    return 1;
}

static const CupPlayerDeathTarget *target_for(unsigned char *receiver)
{
    if(!generation || generation!=cup_rt_generation())
        return 0;
    const uint32_t tag=cup_rt_typeof(receiver);
    if(!original_receiver(tag) || !cup_u_is_known_component(receiver,tag))
        return 0;
    for(uint32_t i=0;i<TARGET_COUNT;++i)
        if(linked[i].receiver_tag==tag)
            return &linked[i];
    return 0;
}

int cup_player_death_resolve(unsigned char *receiver,CupPlayerDeathBinding *out)
{
    const CupPlayerDeathTarget *row=target_for(receiver);
    if (!out || !row)
        return 0;
    *out=(CupPlayerDeathBinding){receiver,generation,row->method};
    return 1;
}

unsigned char *cup_player_death_delegate_new(unsigned char *receiver,const CupPlayerDeathBinding *binding)
{
    const CupPlayerDeathTarget *row=target_for(receiver);
    if(!binding || !row || binding->receiver!=receiver || binding->generation!=generation ||
       binding->method!=row->method)
        return 0;
    return cup_delegate_bind_death_i4(receiver,row->method);
}

static int dispatch(unsigned char *receiver,uint32_t method,uint32_t player,int invoke)
{
    const CupPlayerDeathTarget *row=target_for(receiver);
    if (!row || row->method!=method)
        return 0;
    /* Managed reference identity survives Unity fake null after destruction.
       The target's own CIL decides whether to access its destroyed object. */
    if (invoke)
        row->thunk(receiver,player);
    return 1;
}

int cup_player_death_delegate_validate(unsigned char *snapshot)
{
    return cup_delegate_check_death_i4(snapshot,dispatch);
}

int cup_player_death_delegate_invoke(unsigned char *snapshot,uint32_t player_id_bits)
{
    return cup_delegate_invoke_death_i4(snapshot,player_id_bits,dispatch);
}

int cup_player_death_event_init(CupPlayerDeathEvent *event)
{
    return event && cup_damage_event_init(&event->event,CUP_ON_PLAYER_DEATH_HANDLER_TAG);
}

int cup_player_death_event_add(CupPlayerDeathEvent *event,unsigned char *handler)
{
    return event && event->event.slot.tag==CUP_ON_PLAYER_DEATH_HANDLER_TAG &&
        (!handler || cup_delegate_check_death_i4(handler,dispatch)) && cup_damage_event_add(&event->event,handler);
}

int cup_player_death_event_remove(CupPlayerDeathEvent *event,unsigned char *handler)
{
    return event && event->event.slot.tag==CUP_ON_PLAYER_DEATH_HANDLER_TAG &&
        (!handler || cup_delegate_check_death_i4(handler,dispatch)) && cup_damage_event_remove(&event->event,handler);
}

int cup_player_death_event_invoke(const CupPlayerDeathEvent *event,uint32_t player_id_bits)
{
    CupDelegateRef snap,checked;
    if(!event || !cup_damage_event_read(&event->event,&snap) ||
       !cup_delegate_slot_prepare(&event->event.slot,snap.reference,&checked) ||
       checked.tag!=CUP_ON_PLAYER_DEATH_HANDLER_TAG)
        return 0;
    return !checked.reference || cup_player_death_delegate_invoke(checked.reference,player_id_bits);
}
