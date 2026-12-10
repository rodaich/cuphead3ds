#include "cuphead_player_revive_field.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"

#define EFFECT_TAG UINT32_C(0x02000a09)
static uint32_t generation,payload_bytes,pre_offset,revive_offset;

int cup_player_revive_bind_field(const CupPlayerReviveFieldABI *abi)
{
    const uint32_t current=cup_rt_generation();
    if (!current || current==generation || !abi || abi->owner_tag!=EFFECT_TAG ||
        abi->delegate_tag!=CUP_ON_REVIVE_HANDLER_TAG || (abi->payload_bytes&3u) ||
        abi->payload_bytes<8u || abi->payload_bytes>65532u || (abi->pre_offset&3u) ||
        (abi->revive_offset&3u) || abi->pre_offset==abi->revive_offset ||
        abi->pre_offset>abi->payload_bytes-4u || abi->revive_offset>abi->payload_bytes-4u)
        return 0;
    payload_bytes=abi->payload_bytes;
    pre_offset=abi->pre_offset;
    revive_offset=abi->revive_offset;
    generation=current;
    return 1;
}

static int valid_owner(const unsigned char *effect)
{
    return generation && generation==cup_rt_generation() &&
        cup_rt_matches_payload(effect,EFFECT_TAG,payload_bytes) &&
        cup_u_is_known_component(effect,EFFECT_TAG);
}

static int valid_slot(uint32_t slot)
{
    return slot==CUP_REVIVE_PRE_SLOT || slot==CUP_REVIVE_MAIN_SLOT;
}

static uint32_t slot_offset(uint32_t slot)
{
    return slot==CUP_REVIVE_PRE_SLOT ? pre_offset : revive_offset;
}

static int valid_ref(unsigned char *snapshot)
{
    return !snapshot || cup_player_revive_delegate_validate(snapshot);
}

static int read_slot(const unsigned char *slot,unsigned char **snapshot)
{
    const uint32_t bits=(uint32_t)slot[0] | ((uint32_t)slot[1]<<8) |
        ((uint32_t)slot[2]<<16) | ((uint32_t)slot[3]<<24);
    unsigned char *reference=(unsigned char *)(uintptr_t)bits;
    if (!valid_ref(reference))
        return 0;
    *snapshot=reference;
    return 1;
}

int cup_player_revive_field_read(const unsigned char *effect,uint32_t slot,unsigned char **out)
{
    return out && valid_slot(slot) && valid_owner(effect) && read_slot(effect+slot_offset(slot),out);
}

int cup_player_revive_field_compare_exchange(unsigned char *effect,uint32_t slot,
    unsigned char *desired,unsigned char *expected,unsigned char **observed)
{
    unsigned char *previous;
    if (!observed || !valid_slot(slot) || !valid_owner(effect) || !valid_ref(expected) ||
        !valid_ref(desired) || !read_slot(effect+slot_offset(slot),&previous))
        return 0;
    if (previous==expected && desired!=previous &&
        !cup_rt_store_ref(effect+slot_offset(slot),desired,CUP_ON_REVIVE_HANDLER_TAG))
        return 0;
    *observed=previous;
    return 1;
}

static int update(unsigned char *effect,uint32_t slot,unsigned char *handler,int remove)
{
    unsigned char *previous;
    if (!valid_ref(handler) || !cup_player_revive_field_read(effect,slot,&previous))
        return 0;
    for (;;) {
        unsigned char *expected=previous,*desired;
        const int ok=remove ? cup_delegate_remove(CUP_ON_REVIVE_HANDLER_TAG,expected,handler,&desired) :
            cup_delegate_combine(CUP_ON_REVIVE_HANDLER_TAG,expected,handler,&desired);
        if (!ok || !cup_player_revive_field_compare_exchange(effect,slot,desired,expected,&previous))
            return 0;
        if (previous==expected)
            return 1;
    }
}

int cup_player_revive_field_add(unsigned char *effect,uint32_t slot,unsigned char *handler)
{
    return update(effect,slot,handler,0);
}

int cup_player_revive_field_remove(unsigned char *effect,uint32_t slot,unsigned char *handler)
{
    return update(effect,slot,handler,1);
}

int cup_player_revive_field_clear_after_dispatch(unsigned char *effect)
{
    return valid_owner(effect) && cup_rt_store_ref(effect+revive_offset,0,CUP_ON_REVIVE_HANDLER_TAG);
}

int cup_player_revive_field_dispatch(unsigned char *effect,uint32_t slot,
    CupRevivePositionSource evaluate_position,void *context)
{
    const uint32_t current=cup_rt_generation();
    unsigned char *snapshot;
    if (!evaluate_position || !cup_player_revive_field_read(effect,slot,&snapshot))
        return 0;
    if (!snapshot)
        return 1;
    if (!cup_player_revive_field_read(effect,slot,&snapshot) || !snapshot)
        return 0;
    CupReviveVector3 position;
    if (evaluate_position(effect,&position,context)!=1 || cup_rt_generation()!=current ||
        !cup_player_revive_delegate_invoke(snapshot,position) || cup_rt_generation()!=current)
        return 0;
    return slot==CUP_REVIVE_PRE_SLOT || cup_player_revive_field_clear_after_dispatch(effect);
}
