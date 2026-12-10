#include "cuphead_player_death_field.h"
#include "cuphead_object_arena.h"
#include "cuphead_player_death_delegate.h"
#include "cuphead_unity_objects.h"

#define STATS_TAG UINT32_C(0x02000ad3)
#define EVENT_FIELD UINT32_C(0x04004919)
static uint32_t generation, payload_bytes, offset;

int cup_player_death_bind_field(const CupPlayerDeathFieldABI *abi)
{
    const uint32_t current=cup_rt_generation();
    if (!current || current==generation || !abi || abi->owner_tag!=STATS_TAG ||
        abi->field_token!=EVENT_FIELD || abi->delegate_tag!=CUP_ON_PLAYER_DEATH_HANDLER_TAG ||
        (abi->payload_bytes&3u) || abi->payload_bytes<4u || abi->payload_bytes>65532u ||
        (abi->offset&3u) || abi->offset>abi->payload_bytes-4u)
        return 0;
    offset=abi->offset;
    payload_bytes=abi->payload_bytes;
    generation=current;
    return 1;
}

static int valid_owner(const unsigned char *stats)
{
    return generation && generation==cup_rt_generation() &&
        cup_rt_matches_payload(stats,STATS_TAG,payload_bytes) &&
        cup_u_is_known_component(stats,STATS_TAG);
}

static int valid_ref(unsigned char *snapshot)
{
    return !snapshot || cup_player_death_delegate_validate(snapshot);
}

static int read_slot(const unsigned char *slot,unsigned char **snapshot)
{
    const uint32_t raw=(uint32_t)slot[0] | ((uint32_t)slot[1]<<8) |
        ((uint32_t)slot[2]<<16) | ((uint32_t)slot[3]<<24);
    unsigned char *value=(unsigned char *)(uintptr_t)raw;
    if (!valid_ref(value))
        return 0;
    *snapshot=value;
    return 1;
}

int cup_player_death_field_read(const unsigned char *stats,unsigned char **snapshot)
{
    return snapshot && valid_owner(stats) && read_slot(stats+offset,snapshot);
}

int cup_player_death_field_compare_exchange(unsigned char *stats,unsigned char *desired,
    unsigned char *expected,unsigned char **observed)
{
    unsigned char *previous;
    if (!observed || !valid_owner(stats) || !valid_ref(expected) || !valid_ref(desired) ||
        !read_slot(stats+offset,&previous))
        return 0;
    if (previous==expected && desired!=previous &&
        !cup_rt_store_ref(stats+offset,desired,CUP_ON_PLAYER_DEATH_HANDLER_TAG))
        return 0;
    *observed=previous;
    return 1;
}

static int update(unsigned char *stats,unsigned char *handler,int remove)
{
    unsigned char *previous;
    if (!valid_ref(handler) || !cup_player_death_field_read(stats,&previous))
        return 0;
    for (;;) {
        unsigned char *expected=previous,*desired;
        const int ok=remove ? cup_delegate_remove(CUP_ON_PLAYER_DEATH_HANDLER_TAG,expected,handler,&desired) :
            cup_delegate_combine(CUP_ON_PLAYER_DEATH_HANDLER_TAG,expected,handler,&desired);
        if (!ok || !cup_player_death_field_compare_exchange(stats,desired,expected,&previous))
            return 0;
        if (previous==expected)
            return 1;
    }
}

int cup_player_death_field_add(unsigned char *stats,unsigned char *handler)
{
    return update(stats,handler,0);
}

int cup_player_death_field_remove(unsigned char *stats,unsigned char *handler)
{
    return update(stats,handler,1);
}
