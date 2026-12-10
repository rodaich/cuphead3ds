#include "cuphead_playerdata_list.h"
#include "cuphead_object_arena.h"

static _Alignas(8) unsigned char arena[1024], tight[40], other[512];

static uint32_t word(const unsigned char *p)
{
    return (uint32_t)p[0] | (uint32_t)p[1]<<8 | (uint32_t)p[2]<<16 | (uint32_t)p[3]<<24;
}

static unsigned char *backing(const unsigned char *list)
{
    return (unsigned char *)(uintptr_t)word(list+CUP_PLAYERDATA_LIST_ITEMS);
}

int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena))
        return 1;
    unsigned char *w1=cup_u_new_playerdata_weapon_list(), *w2=cup_u_new_playerdata_weapon_list(),
        *s=cup_u_new_playerdata_super_list(), *c=cup_u_new_playerdata_charm_list(),
        *z=cup_u_new_playerdata_zone_list(), *i=cup_u_new_playerdata_int32_list();
    if (!w1 || !w2 || !s || !c || !z || !i || w1==w2)
        return 2;
    CupPlayerDataListInitialState ws, ws2, ss, cs;
    if (!cup_u_read_initial_playerdata_list(CUP_PLAYERDATA_LIST_WEAPON,w1,&ws) ||
        !cup_u_read_initial_playerdata_list(CUP_PLAYERDATA_LIST_WEAPON,w2,&ws2) ||
        !cup_u_read_initial_playerdata_list(CUP_PLAYERDATA_LIST_SUPER,s,&ss) ||
        !cup_u_read_initial_playerdata_list(CUP_PLAYERDATA_LIST_CHARM,c,&cs) ||
        ws.items!=ws2.items || ws.items==ss.items || ws.items==cs.items || ss.items==cs.items ||
        !cup_rt_matches_payload(ws.items,CUP_PLAYERDATA_WEAPON_ARRAY_TAG,8) ||
        !cup_rt_matches_payload(ss.items,CUP_PLAYERDATA_SUPER_ARRAY_TAG,8) ||
        !cup_rt_matches_payload(cs.items,CUP_PLAYERDATA_CHARM_ARRAY_TAG,8))
        return 3;
    const uint32_t checkpoint=cup_rt_allocation_checkpoint();
    if (cup_u_playerdata_weapon_list_add(c,3) || cup_u_playerdata_weapon_list_add(s,3) ||
        cup_u_playerdata_weapon_list_add(z,3) || cup_u_playerdata_weapon_list_add(i,3) ||
        cup_rt_allocation_checkpoint()!=checkpoint)
        return 4;

    if (!cup_u_playerdata_weapon_list_add(w1,UINT32_C(0x80000000)))
        return 5;
    unsigned char *items=backing(w1);
    if (!cup_rt_matches_payload(items,CUP_PLAYERDATA_WEAPON_ARRAY_TAG,24) ||
        word(items)!=4 || word(items+4)!=4 || word(items+8)!=UINT32_C(0x80000000) ||
        word(items+12) || word(items+16) || word(items+20) ||
        word(w1+CUP_PLAYERDATA_LIST_SIZE)!=1 || word(w1+CUP_PLAYERDATA_LIST_VERSION)!=1 ||
        backing(w2)!=ws.items || word(ws.items) || cup_rt_allocation_checkpoint()!=checkpoint+32)
        return 6;
    if (!cup_u_playerdata_weapon_list_add(w1,UINT32_C(0x11223344)) ||
        !cup_u_playerdata_weapon_list_add(w1,UINT32_C(0x11223344)) ||
        !cup_u_playerdata_weapon_list_add(w1,UINT32_C(0xffffffff)) ||
        cup_u_playerdata_weapon_list_add(w1,1) ||
        backing(w1)!=items || word(w1+CUP_PLAYERDATA_LIST_SIZE)!=4 ||
        word(w1+CUP_PLAYERDATA_LIST_VERSION)!=4 ||
        word(items+8)!=UINT32_C(0x80000000) || word(items+12)!=UINT32_C(0x11223344) ||
        word(items+16)!=UINT32_C(0x11223344) || word(items+20)!=UINT32_C(0xffffffff) ||
        cup_rt_allocation_checkpoint()!=checkpoint+32)
        return 7;

    if (!cup_u_playerdata_weapon_list_add(w2,UINT32_C(0x55)) ||
        backing(w2)==items || word(backing(w2)+8)!=UINT32_C(0x55))
        return 8;
    unsigned char *bad=backing(w2);
    bad[4]=8;
    if (cup_u_playerdata_weapon_list_add(w2,0) || word(w2+CUP_PLAYERDATA_LIST_SIZE)!=1 ||
        word(w2+CUP_PLAYERDATA_LIST_VERSION)!=1)
        return 9;

    if (!cup_rt_bind_arena(tight,sizeof tight) ||
        !(w1=cup_u_new_playerdata_weapon_list()) || cup_u_playerdata_weapon_list_add(w1,1) ||
        !cup_u_read_initial_playerdata_list(CUP_PLAYERDATA_LIST_WEAPON,w1,&ws) ||
        cup_rt_allocation_checkpoint()!=sizeof tight)
        return 10;

    if (!cup_rt_bind_arena(other,sizeof other) || cup_u_playerdata_weapon_list_add(w2,1) ||
        !(w1=cup_u_new_playerdata_weapon_list()) ||
        !cup_u_playerdata_weapon_list_add(w1,UINT32_C(0x87)) || backing(w1)==ws.items ||
        word(backing(w1)+8)!=UINT32_C(0x87))
        return 11;

    return 0;
}
