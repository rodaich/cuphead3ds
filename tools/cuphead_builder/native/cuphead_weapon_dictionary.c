#include "cuphead_weapon_dictionary.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"

enum { LIMIT=24, HEAD=8, STRIDE=8, CAPACITY=HEAD+LIMIT*STRIDE };

static uint32_t word(const unsigned char *p)
{
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
static void put(unsigned char *p,uint32_t v)
{
    for (uint32_t i=0;i<4;++i)
        p[i]=(unsigned char)(v>>(8u*i));
}
static int current(const unsigned char *dict)
{
    uint32_t generation=cup_rt_generation();
    return generation && cup_rt_matches_payload(dict,CUP_WEAPON_DICTIONARY_TAG,CAPACITY) &&
        word(dict)==generation && word(dict+4)<=LIMIT;
}
static uint32_t index_of(const unsigned char *dict,uint32_t key)
{
    uint32_t count=word(dict+4),i=0;
    while(i<count && word(dict+HEAD+i*STRIDE)!=key)
        ++i;
    return i;
}
static int good(CupWeaponDictionaryType accepts,unsigned char *value,uint32_t *tag)
{
    if (!accepts)
        return 0;
    *tag=value?cup_rt_typeof(value):0x02000a5du;
    return !value || (*tag && accepts(*tag) && cup_u_is_known_component(value,*tag));
}

unsigned char *cup_u_new_weapon_dictionary(void)
{
    const uint32_t generation=cup_rt_generation();
    unsigned char *ret=generation?cup_rt_new(CUP_WEAPON_DICTIONARY_TAG,CAPACITY):0;
    if (ret)
        put(ret,generation);
    return ret;
}
int cup_u_weapon_dictionary_get(const unsigned char *dict,uint32_t key,
                                CupWeaponDictionaryType accepts,unsigned char **out)
{
    if (!out || !current(dict))
        return 0;
    const uint32_t i=index_of(dict,key);
    if (i==word(dict+4))
        return 0;
    unsigned char *candidate=(unsigned char *)(uintptr_t)word(dict+HEAD+i*STRIDE+4);
    uint32_t tag;
    if (!good(accepts,candidate,&tag))
        return 0;
    *out=candidate;
    return 1;
}
int cup_u_weapon_dictionary_set(unsigned char *dict,uint32_t key,
                                CupWeaponDictionaryType accepts,unsigned char *value)
{
    uint32_t tag;
    if (!current(dict) || !good(accepts,value,&tag))
        return 0;
    const uint32_t i=index_of(dict,key), count=word(dict+4);
    if (i>=LIMIT || !cup_rt_store_ref(dict+HEAD+i*STRIDE+4,value,tag))
        return 0;
    if (i==count) {
        put(dict+HEAD+i*STRIDE,key);
        put(dict+4,count+1);
    }
    return 1;
}
