#include "cuphead_playerdata_list.h"
#include "cuphead_object_arena.h"

static _Alignas(8) unsigned char arena[512], other[512], tiny[16];

static _Alignas(8) unsigned char puzzle_arena[512], puzzle_oom[72];

static uint32_t word(const unsigned char *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1]<<8) | ((uint32_t)p[2]<<16) | ((uint32_t)p[3]<<24);
}

static unsigned char *backing(unsigned char *list)
{
    return (unsigned char *)(uintptr_t)word(list+CUP_PLAYERDATA_LIST_ITEMS);
}

static int test_puzzle_list(void)
{
    const uint32_t authored_fixture[8]={0u,1u,UINT32_MAX,3u,4u,UINT32_MAX,6u,7u};
    uint32_t out=45u;
    if (!cup_rt_bind_arena(puzzle_arena,sizeof puzzle_arena))
        return 11;

    unsigned char *list=cup_u_new_playerdata_int32_list();
    unsigned char *other_list=cup_u_new_playerdata_zone_list();
    if (!list || !other_list || !cup_u_playerdata_int32_list_count(list,&out) || out ||
        cup_u_playerdata_int32_list_get_item(list,0,&out) || out ||
        cup_u_playerdata_int32_list_add(other_list,0) ||
        cup_u_playerdata_int32_list_remove(other_list,0,&out) || out)
        return 12;
    unsigned char *empty=backing(list), *four=0, *eight=0;
    for (uint32_t i=0;i<8u;++i) {
        if (!cup_u_playerdata_int32_list_add(list,authored_fixture[i]) ||
            !cup_u_playerdata_int32_list_count(list,&out) || out!=i+1u ||
            word(list+CUP_PLAYERDATA_LIST_VERSION)!=i+1u)
            return 13;
        if (!i) four=backing(list);
        if (i==4u) eight=backing(list);
        if (backing(list)!=(i<4u?four:eight))
            return 14;
    }
    if (word(four)!=4u || word(eight)!=8u || word(empty) ||
        cup_u_playerdata_int32_list_add(list,9u) ||
        backing(list)!=eight || word(list+CUP_PLAYERDATA_LIST_VERSION)!=8u)
        return 15;
    for (uint32_t i=0;i<8u;++i)
        if (!cup_u_playerdata_int32_list_get_item(list,i,&out) || out!=authored_fixture[i])
            return 16;
    if (cup_u_playerdata_int32_list_get_item(list,UINT32_MAX,&out) || out!=7u ||
        cup_u_playerdata_int32_list_get_item(list,8u,&out) || out!=7u ||
        !cup_u_playerdata_int32_list_remove(list,99u,&out) || out ||
        word(list+CUP_PLAYERDATA_LIST_VERSION)!=8u)
        return 17;
    if (!cup_u_playerdata_int32_list_remove(list,UINT32_MAX,&out) || out!=1u ||
        !cup_u_playerdata_int32_list_count(list,&out) || out!=7u || backing(list)!=eight ||
        word(list+CUP_PLAYERDATA_LIST_VERSION)!=9u || word(eight+8u+4u*7u))
        return 18;
    for (uint32_t i=0;i<7u;++i)
        if (!cup_u_playerdata_int32_list_get_item(list,i,&out) || out!=authored_fixture[i+(i>=2u)])
            return 19;
    /* Exact zero loses its slot too; the unchosen duplicate survives. */
    if (!cup_u_playerdata_int32_list_remove(list,0u,&out) || out!=1u ||
        !cup_u_playerdata_int32_list_get_item(list,0u,&out) || out!=1u ||
        !cup_u_playerdata_int32_list_remove(list,7u,&out) || out!=1u ||
        !cup_u_playerdata_int32_list_get_item(list,3u,&out) || out!=UINT32_MAX ||
        !cup_u_playerdata_int32_list_count(list,&out) || out!=5u ||
        word(list+CUP_PLAYERDATA_LIST_VERSION)!=11u || word(eight+8u+4u*5u))
        return 20;
    /* Invalid lookups do not write outputs; even a live array cannot pass as
     * the generation's list. OOM on second growth keeps the list untouched. */
    if (!cup_rt_bind_arena(puzzle_oom,sizeof puzzle_oom) ||
        cup_u_playerdata_int32_list_count(list,&out) || out!=5u ||
        !(list=cup_u_new_playerdata_int32_list()))
        return 21;
    for (uint32_t i=0;i<4u;++i)
        if (!cup_u_playerdata_int32_list_add(list,authored_fixture[i]))
            return 22;
    four=backing(list);
    uint32_t used=cup_rt_allocation_checkpoint();
    if (cup_u_playerdata_int32_list_add(list,4u) ||
        used!=cup_rt_allocation_checkpoint() || backing(list)!=four ||
        !cup_u_playerdata_int32_list_count(list,&out) || out!=4u ||
        word(list+CUP_PLAYERDATA_LIST_VERSION)!=4u)
        return 23;
    for (uint32_t i=0;i<4u;++i)
        if (!cup_u_playerdata_int32_list_get_item(list,i,&out) || out!=authored_fixture[i])
            return 24;
    four[4]=8;
    if (cup_u_playerdata_int32_list_count(list,&out) ||
        cup_u_playerdata_int32_list_remove(list,1u,&out) ||
        cup_u_playerdata_int32_list_add(list,1u) || out!=3u ||
        word(list+CUP_PLAYERDATA_LIST_VERSION)!=4u)
        return 25;
    return 0;
}

int main(void)
{
    const enum CupPlayerDataListType z = CUP_PLAYERDATA_LIST_ZONE, i = CUP_PLAYERDATA_LIST_INT32;
    const enum CupPlayerDataListType unknown = (enum CupPlayerDataListType)0;
    CupPlayerDataListInitialState a, b, c, expect;
    if (cup_u_init_playerdata_list_class(z) || cup_u_new_playerdata_list(z) ||
        !cup_rt_bind_arena(arena, sizeof arena))
        return 1;
    unsigned char *za = cup_rt_new(CUP_PLAYERDATA_ZONE_LIST_TAG, CUP_PLAYERDATA_LIST_BYTES);
    if (!za || cup_u_construct_playerdata_list(z, za) ||
        cup_u_init_playerdata_list_class(unknown) || cup_u_new_playerdata_list(unknown) ||
        !cup_u_init_playerdata_list_class(z))
        return 2;
    const uint32_t checkpoint = cup_rt_allocation_checkpoint();
    if (!cup_u_init_playerdata_list_class(z) || checkpoint != cup_rt_allocation_checkpoint() ||
        cup_u_construct_playerdata_list(i, za) || !cup_u_construct_playerdata_list(z, za) ||
        cup_u_construct_playerdata_list(z, za))
        return 3;

    unsigned char *zb = cup_u_new_playerdata_list(z), *ia = cup_u_new_playerdata_list(i),
        *ib = cup_u_new_playerdata_list(i);
    if (!zb || !ia || !ib || za == zb || ia == ib ||
        !cup_u_read_initial_playerdata_list(z, za, &a) ||
        !cup_u_read_initial_playerdata_list(z, zb, &b) ||
        !cup_u_read_initial_playerdata_list(i, ia, &c) ||
        !cup_u_read_initial_playerdata_list(i, ib, &expect) ||
        a.items != b.items || c.items != expect.items || a.items == c.items ||
        a.size || a.version || b.size || b.version || c.size || c.version ||
        !cup_rt_matches_payload(a.items, CUP_PLAYERDATA_ZONE_ARRAY_TAG, 8) ||
        !cup_rt_matches_payload(c.items, CUP_PLAYERDATA_INT32_ARRAY_TAG, 8))
        return 4;

    /* Only the readonly class static satisfies identity, even if another
     * true empty array has the proper runtime type and layout. */
    unsigned char *alternate = cup_rt_new_array(CUP_PLAYERDATA_INT32_ARRAY_TAG, 0, 4);
    if (!alternate || !cup_rt_store_ref(ia, alternate, CUP_PLAYERDATA_INT32_ARRAY_TAG) ||
        cup_u_read_initial_playerdata_list(i, ia, &expect) || expect.items != c.items ||
        cup_u_read_initial_playerdata_list(z, ib, &expect))
        return 5;

    /* An apparently tagged interior pointer is not an arena allocation. */
    unsigned char *shell = cup_rt_new(CUP_PLAYERDATA_ZONE_LIST_TAG, 24);
    if (!shell)
        return 6;
    for (unsigned x = 0; x < 4; ++x)
        shell[x] = (unsigned char)(CUP_PLAYERDATA_ZONE_LIST_TAG >> (8 * x));
    shell[4] = CUP_PLAYERDATA_LIST_BYTES;
    if (cup_u_construct_playerdata_list(z, shell + 8))
        return 7;

    /* Current-generation malformed backing fails closed, rather than silently
     * creating another static. */
    ((unsigned char *)a.items)[4] = 8;
    if (cup_u_read_initial_playerdata_list(z, za, &expect) || expect.items != c.items ||
        cup_u_init_playerdata_list_class(z))
        return 8;

    if (!cup_rt_bind_arena(tiny, sizeof tiny) ||
        cup_u_read_initial_playerdata_list(i, ib, &expect) ||
        cup_u_new_playerdata_list(z) || !cup_u_init_playerdata_list_class(z) ||
        cup_u_init_playerdata_list_class(i) || cup_rt_allocation_checkpoint() != sizeof tiny)
        return 9;

    if (!cup_rt_bind_arena(other, sizeof other) ||
        cup_u_construct_playerdata_list(z, za) ||
        !(ia = cup_u_new_playerdata_list(i)) ||
        !(za = cup_u_new_playerdata_list(z)) ||
        !cup_u_read_initial_playerdata_list(i, ia, &expect) || expect.items == c.items ||
        !cup_u_read_initial_playerdata_list(z, za, &expect) || expect.items == a.items)
        return 10;

    return test_puzzle_list();
}
