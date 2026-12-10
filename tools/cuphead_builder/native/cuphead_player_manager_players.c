#include "cuphead_player_manager_players.h"

#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"

enum { BYTES=16, GENERATION=0, STATE=4, VALUES=8, PUBLISHED=4 };
static unsigned char *published;
static uint32_t published_generation;
static uint32_t character_choice_generation;
static uint32_t character_choice_value;

int cup_u_read_player1_is_mugman(uint32_t *value)
{
    const uint32_t generation=cup_rt_generation();
    if (!value || !generation)
        return 0;
    *value=generation==character_choice_generation ? character_choice_value : 0;
    return 1;
}

int cup_u_write_player1_is_mugman(uint32_t value)
{
    const uint32_t generation=cup_rt_generation();
    if (!generation || value>1u)
        return 0;
    character_choice_value=value;
    character_choice_generation=generation;
    return 1;
}

static uint32_t word(const unsigned char *p)
{
    return (uint32_t)p[0] | (uint32_t)p[1]<<8 | (uint32_t)p[2]<<16 | (uint32_t)p[3]<<24;
}

static void put(unsigned char *p, uint32_t value)
{
    for (unsigned i=0; i<4; ++i)
        p[i]=(unsigned char)(value>>(8u*i));
}

static int shape(const unsigned char *dictionary, uint32_t generation)
{
    return generation &&
        cup_rt_matches_payload(dictionary,CUP_PLAYER_MANAGER_PLAYERS_TAG,BYTES) &&
        word(dictionary+GENERATION)==generation;
}

static int current(const unsigned char *dictionary)
{
    const uint32_t generation=cup_rt_generation();
    if (generation!=published_generation || dictionary!=published || !shape(dictionary,generation))
        return 0;
    const uint32_t state=word(dictionary+STATE);
    return state==PUBLISHED || state==(PUBLISHED|1u) || state==(PUBLISHED|3u);
}

static int supported_actor(unsigned char *actor)
{
    if (!actor)
        return 1;
    const uint32_t tag=cup_rt_typeof(actor);
    /* These are the exact enrolled factory receiver types. A destroyed Unity
     * object still has CLR reference identity; preserve its registered tombstone
     * rather than substituting null or applying UnityEngine.Object equality. */
    return (tag==0x02000a1du || tag==0x02000a99u || tag==0x020009ddu) &&
        cup_u_is_known_component(actor,tag);
}

unsigned char *cup_u_new_player_manager_players(void)
{
    const uint32_t generation=cup_rt_generation();
    unsigned char *dictionary=generation ? cup_rt_new(CUP_PLAYER_MANAGER_PLAYERS_TAG,BYTES) : 0;
    if (dictionary)
        put(dictionary+GENERATION,generation);
    return dictionary;
}

int cup_u_publish_player_manager_players(unsigned char *dictionary)
{
    const uint32_t generation=cup_rt_generation();
    if (!shape(dictionary,generation) || word(dictionary+STATE) ||
        word(dictionary+VALUES) || word(dictionary+VALUES+4))
        return 0;
    put(dictionary+STATE,PUBLISHED);
    published=dictionary;
    published_generation=generation;
    return 1;
}

int cup_u_read_player_manager_players(unsigned char **dictionary)
{
    if (!dictionary || !current(published))
        return 0;
    *dictionary=published;
    return 1;
}

int cup_u_player_manager_players_add(unsigned char *dictionary,uint32_t key,unsigned char *actor)
{
    if (actor || key>1 || !current(dictionary) ||
        word(dictionary+STATE)!=(key ? (PUBLISHED|1u) : PUBLISHED))
        return 0;
    put(dictionary+STATE,word(dictionary+STATE)|(1u<<key));
    return 1;
}

int cup_u_player_manager_players_set(unsigned char *dictionary,uint32_t key,unsigned char *actor)
{
    if (key>1 || !current(dictionary) || !(word(dictionary+STATE)&(1u<<key)) ||
        !supported_actor(actor))
        return 0;
    /* A null writes a zero reference but never removes an existing key. */
    const uint32_t tag=actor ? cup_rt_typeof(actor) : 0x02000a1du;
    return cup_rt_store_ref(dictionary+VALUES+4u*key,actor,tag);
}

int cup_u_player_manager_players_get(const unsigned char *dictionary,uint32_t key,unsigned char **actor)
{
    if (!actor || key>1 || !current(dictionary) || !(word(dictionary+STATE)&(1u<<key)))
        return 0;
    unsigned char *value=(unsigned char *)(uintptr_t)word(dictionary+VALUES+4u*key);
    if (!supported_actor(value))
        return 0;
    *actor=value;
    return 1;
}


#define CHALICE_ARRAY_TAG UINT32_C(0x02c00002)
static unsigned char *chalice_history;
static uint32_t chalice_history_generation;

static int chalice_history_shape(const unsigned char *p)
{
    return cup_rt_matches_payload(p,CHALICE_ARRAY_TAG,6u) && word(p)==2u;
}

int cup_u_publish_player_was_chalice(unsigned char *array)
{
    uint32_t generation=cup_rt_generation();
    if (!generation || generation==chalice_history_generation || !chalice_history_shape(array) ||
        array[4] || array[5])
        return 0;
    chalice_history=array;
    chalice_history_generation=generation;
    return 1;
}

int cup_u_read_player_was_chalice(unsigned char **array)
{
    uint32_t generation=cup_rt_generation();
    if (!array || !generation || generation!=chalice_history_generation ||
        !chalice_history_shape(chalice_history))
        return 0;
    *array=chalice_history;
    return 1;
}
