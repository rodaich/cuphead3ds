#ifndef CUPHEAD_PLAYER_MANAGER_PLAYERS_H
#define CUPHEAD_PLAYER_MANAGER_PLAYERS_H

#include <stdint.h>

/* Allocator and static-field operations for the verified PlayerManager.players
 * Dictionary<PlayerId, AbstractPlayerController> Awake prefix only. Each real
 * newobj/stsfld pair installs fresh backing in this arena generation; reads do
 * not synthesize a managed object when Awake has not published one. */
#define CUP_PLAYER_MANAGER_PLAYERS_TAG UINT32_C(0x02b0000d)
unsigned char *cup_u_new_player_manager_players(void);
int cup_u_publish_player_manager_players(unsigned char *dictionary);
int cup_u_read_player_manager_players(unsigned char **dictionary);

/* Closed subset: Awake adds PlayerId 0 then 1 with null; subsequent
 * GetPlayer, SetPlayer and ClearPlayer share that exact backing. No arbitrary
 * keys, insertion by set_Item, enumeration, removal, or managed exceptions.
 * Status and CLR value are separate: a present null succeeds, an absent or
 * unsupported key fails without changing any state or output. */
int cup_u_player_manager_players_add(unsigned char *dictionary, uint32_t key, unsigned char *actor);
int cup_u_player_manager_players_set(unsigned char *dictionary, uint32_t key, unsigned char *actor);
int cup_u_player_manager_players_get(const unsigned char *dictionary, uint32_t key, unsigned char **actor);

#endif
