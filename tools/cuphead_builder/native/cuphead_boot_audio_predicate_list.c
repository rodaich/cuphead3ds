#include "cuphead_boot_audio_predicate_list.h"
#include "cuphead_object_arena.h"

#define LIST_TAG UINT32_C(0x02b00023)
#define ARRAY_TAG UINT32_C(0x02d00022)
enum { COUNT=0, ITEMS=4, AUTOGROW=8, BYTES=12, INITIAL=10 };

static uint32_t word(const unsigned char *p)
{
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}

static void set_word(unsigned char *p,uint32_t value)
{
    for (uint32_t i=0;i<4u;++i) p[i]=(unsigned char)(value>>(8u*i));
}

static unsigned char *items(const unsigned char *p)
{
    return (unsigned char *)(uintptr_t)word(p+ITEMS);
}

unsigned char *cup_boot_audio_predicate_new(uint32_t g)
{
    if (!g || g!=cup_rt_generation()) return 0;
    unsigned char *list=cup_rt_new(LIST_TAG,BYTES);
    unsigned char *array=cup_rt_new_mapped_array(ARRAY_TAG,INITIAL,4,0);
    if (!list || !array || !cup_rt_store_ref(list+ITEMS,array,ARRAY_TAG)) return 0;
    list[AUTOGROW]=1;
    return list;
}

int cup_boot_audio_predicate_state(uint32_t g,const unsigned char *list,uint32_t *count,uint32_t *capacity)
{
    if (!g || g!=cup_rt_generation() || !count || !capacity || count==capacity ||
        !cup_rt_matches_payload(list,LIST_TAG,BYTES) || list[AUTOGROW]!=1) return 0;
    uint32_t cap=0,used=word(list+COUNT);
    if (!cup_rt_read_mapped_array_count(items(list),ARRAY_TAG,4,0,&cap) || cap<INITIAL || used>cap) return 0;
    *count=used;
    *capacity=cap;
    return 1;
}

int cup_boot_audio_predicate_add(uint32_t g,unsigned char *list,unsigned char *value)
{
    uint32_t count,capacity;
    if (!cup_boot_audio_predicate_state(g,list,&count,&capacity) ||
        (value && cup_rt_typeof(value)!=CUP_BOOT_AUDIO_PREDICATE_TAG)) return 0;
    unsigned char *old=items(list),*array=old;
    if (count==capacity) {
        if (capacity>UINT32_MAX/2u) return 0;
        array=cup_rt_new_mapped_array(ARRAY_TAG,capacity*2u,4,0);
        if (!array) return 0;
        for (uint32_t i=0;i<capacity;++i) {
            unsigned char *a=cup_rt_array_reference_slot(old,ARRAY_TAG,i);
            unsigned char *b=cup_rt_array_reference_slot(array,ARRAY_TAG,i);
            if (!a || !b || !cup_rt_store_ref(b,(unsigned char *)(uintptr_t)word(a),CUP_BOOT_AUDIO_PREDICATE_TAG))
                return 0;
        }
    }
    unsigned char *slot=cup_rt_array_reference_slot(array,ARRAY_TAG,count);
    if (!slot || !cup_rt_store_ref(slot,value,CUP_BOOT_AUDIO_PREDICATE_TAG)) return 0;
    if (array!=old && !cup_rt_store_ref(list+ITEMS,array,ARRAY_TAG)) return 0;
    set_word(list+COUNT,count+1u);
    return 1;
}

int cup_boot_audio_predicate_get(uint32_t g,const unsigned char *list,uint32_t index,unsigned char **out)
{
    uint32_t count,capacity;
    if (!out || !cup_boot_audio_predicate_state(g,list,&count,&capacity) || index>=count) return 0;
    unsigned char *slot=cup_rt_array_reference_slot(items(list),ARRAY_TAG,index);
    if (!slot) return 0;
    unsigned char *value=(unsigned char *)(uintptr_t)word(slot);
    if (value && cup_rt_typeof(value)!=CUP_BOOT_AUDIO_PREDICATE_TAG) return 0;
    *out=value;
    return 1;
}
