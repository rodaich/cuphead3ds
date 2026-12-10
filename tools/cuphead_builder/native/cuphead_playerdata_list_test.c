#include "cuphead_playerdata_list.h"
#include "cuphead_object_arena.h"

static _Alignas(8) unsigned char arena[512], other[512], tiny[16];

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

    return 0;
}
