#include "cuphead_object_arena.h"
#include "cuphead_player_manager_players.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

static _Alignas(8) unsigned char storage[768], another_arena[128];

#define CHECK(cond) do { if (!(cond)) return __LINE__; } while (0)

static unsigned char *component(uint32_t tag, unsigned char **owner)
{
    *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *actor=cup_rt_new(tag,4);
    if (!*owner || !actor || !cup_u_register(*owner,*owner) || !cup_u_register(actor,*owner))
        return 0;
    return actor;
}

int main(void)
{
    unsigned char *out=storage;
    uint32_t flag=77u;
    CHECK(!cup_u_read_player1_is_mugman(&flag) && flag==77u);
    CHECK(!cup_u_write_player1_is_mugman(1u));
    CHECK(!cup_u_read_player_manager_players(&out) && out==storage);
    CHECK(!cup_u_new_player_manager_players());
    CHECK(cup_rt_bind_arena(storage,sizeof storage));
    CHECK(!cup_u_read_player1_is_mugman(0));
    CHECK(cup_u_read_player1_is_mugman(&flag) && flag==0u);
    CHECK(cup_u_write_player1_is_mugman(1u));
    CHECK(!cup_u_write_player1_is_mugman(2u));
    CHECK(cup_u_read_player1_is_mugman(&flag) && flag==1u);
    CHECK(!cup_u_read_player_manager_players(&out) && out==storage);
    unsigned char *first=cup_u_new_player_manager_players();
    CHECK(first && cup_rt_typeof(first)==CUP_PLAYER_MANAGER_PLAYERS_TAG);
    CHECK(!cup_u_player_manager_players_add(first,0,0));
    CHECK(!cup_u_publish_player_manager_players(first+4));
    unsigned char *unissued=cup_rt_new(CUP_PLAYER_MANAGER_PLAYERS_TAG,16);
    CHECK(unissued && !cup_u_publish_player_manager_players(unissued));
    CHECK(cup_u_publish_player_manager_players(first));
    CHECK(!cup_u_publish_player_manager_players(first));
    CHECK(cup_u_read_player_manager_players(&out) && out==first);
    CHECK(!cup_u_player_manager_players_get(first,0,&out) && out==first);
    CHECK(!cup_u_player_manager_players_set(first,0,0));
    CHECK(!cup_u_player_manager_players_add(first,1,0));
    unsigned char *owner1=0,*owner2=0,*other_owner=0;
    unsigned char *player1=component(0x02000a1du,&owner1);
    unsigned char *player2=component(0x02000a99u,&owner2);
    unsigned char *wrong_type=component(0x02000a1eu,&other_owner);
    unsigned char *unregistered=cup_rt_new(0x020009ddu,4);
    CHECK(player1 && player2 && wrong_type && unregistered);
    CHECK(!cup_u_player_manager_players_add(first,0,player1));
    CHECK(cup_u_player_manager_players_add(first,0,0));
    CHECK(!cup_u_player_manager_players_add(first,0,0));
    CHECK(cup_u_player_manager_players_get(first,0,&out) && !out);
    CHECK(cup_u_player_manager_players_add(first,1,0));
    CHECK(cup_u_player_manager_players_set(first,0,player1));
    CHECK(cup_u_player_manager_players_set(first,1,player2));
    CHECK(cup_u_player_manager_players_get(first,1,&out) && out==player2);
    CHECK(!cup_u_player_manager_players_get(first,UINT32_MAX,&out) && out==player2);
    CHECK(!cup_u_player_manager_players_set(first,2,player1));
    CHECK(!cup_u_player_manager_players_set(first,0,unregistered));
    CHECK(!cup_u_player_manager_players_set(first,0,wrong_type));
    CHECK(!cup_u_player_manager_players_set(first,0,owner1));
    CHECK(cup_u_player_manager_players_get(first,0,&out) && out==player1);
    CHECK(cup_u_finalize_destroy(owner1) && cup_u_equal(player1,0));
    CHECK(cup_u_player_manager_players_get(first,0,&out) && out==player1);
    CHECK(cup_u_player_manager_players_set(first,0,0));
    CHECK(cup_u_player_manager_players_get(first,0,&out) && !out);
    CHECK(cup_u_player_manager_players_get(first,1,&out) && out==player2);
    unsigned char *second=cup_u_new_player_manager_players();
    CHECK(second && second!=first);
    CHECK(cup_u_read_player_manager_players(&out) && out==first);
    CHECK(cup_u_publish_player_manager_players(second));
    CHECK(cup_u_read_player_manager_players(&out) && out==second);
    CHECK(!cup_u_player_manager_players_get(first,1,&out) && out==second);
    CHECK(!cup_u_player_manager_players_get(second,1,&out) && out==second);
    CHECK(!cup_u_player_manager_players_set(first,1,0));
    CHECK(cup_u_player_manager_players_add(second,0,0));
    CHECK(cup_u_player_manager_players_add(second,1,0));
    CHECK(cup_u_player_manager_players_get(second,1,&out) && !out);
    CHECK(cup_u_read_player1_is_mugman(&flag) && flag==1u);
    CHECK(cup_u_write_player1_is_mugman(0u));
    CHECK(cup_u_read_player1_is_mugman(&flag) && flag==0u);
    CHECK(cup_u_write_player1_is_mugman(1u));
    CHECK(cup_rt_bind_arena(another_arena,sizeof another_arena));
    CHECK(cup_u_read_player1_is_mugman(&flag) && flag==0u);
    CHECK(!cup_u_read_player_manager_players(&out) && !out);
    CHECK(!cup_u_publish_player_manager_players(second));
    unsigned char *third=cup_u_new_player_manager_players();
    CHECK(third && cup_u_publish_player_manager_players(third));
    CHECK(cup_u_player_manager_players_add(third,0,0));
    CHECK(!cup_u_player_manager_players_set(third,0,player2));
    CHECK(cup_u_player_manager_players_get(third,0,&out) && !out);
    return 0;
}
