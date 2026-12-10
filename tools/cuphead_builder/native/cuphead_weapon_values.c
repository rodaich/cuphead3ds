#include "cuphead_weapon_values.h"
#include "cuphead_object_arena.h"

enum { CLI_I4=0x08, WIDTH=4, HEADER_BYTES=8 };
static uint32_t generation;
static uint32_t source_words[CUP_WEAPON_VALUES_COUNT];

int cup_u_bind_weapon_values(const CupWeaponValuesABI *abi)
{
    const uint32_t current=cup_rt_generation();
    if (!current || current==generation || !abi || abi->generation!=current ||
        abi->enum_type!=CUP_WEAPON_TYPE_TOKEN || abi->element_cli_type!=CLI_I4 ||
        abi->count!=CUP_WEAPON_VALUES_COUNT || !abi->words)
        return 0;
    for (uint32_t i=1;i<CUP_WEAPON_VALUES_COUNT;++i)
        if (abi->words[i-1]>abi->words[i])
            return 0;
    /* Snapshot only after full receipt validation; no live borrowed table. */
    for (uint32_t i=0;i<CUP_WEAPON_VALUES_COUNT;++i)
        ((volatile uint32_t *)source_words)[i]=abi->words[i];
    generation=current;
    return 1;
}

unsigned char *cup_u_clone_weapon_values(void)
{
    if (!generation || generation!=cup_rt_generation())
        return 0;
    unsigned char *array=cup_rt_new_array(CUP_WEAPON_VALUES_ARRAY_TAG,CUP_WEAPON_VALUES_COUNT,WIDTH);
    if (!array)
        return 0;
    unsigned char *first=cup_rt_array_element(array,CUP_WEAPON_VALUES_ARRAY_TAG,0);
    if (!first)
        __builtin_trap(); /* The checked allocator has just built this shape. */
    for (uint32_t i=0;i<CUP_WEAPON_VALUES_COUNT;++i)
        for (uint32_t j=0;j<WIDTH;++j)
            first[WIDTH*i+j]=(unsigned char)(source_words[i]>>(8u*j));
    return array;
}

static int valid_array(const unsigned char *array)
{
    return generation && generation==cup_rt_generation() &&
        cup_rt_matches_payload(array,CUP_WEAPON_VALUES_ARRAY_TAG,HEADER_BYTES+CUP_WEAPON_VALUES_COUNT*WIDTH) &&
        array[0]==CUP_WEAPON_VALUES_COUNT && !array[1] && !array[2] && !array[3] &&
        array[4]==WIDTH && !array[5] && !array[6] && !array[7];
}

int cup_u_weapon_values_length(const unsigned char *array,uint32_t *out)
{
    if (!out || !valid_array(array))
        return 0;
    *out=CUP_WEAPON_VALUES_COUNT;
    return 1;
}

int cup_u_weapon_values_element(const unsigned char *array,uint32_t index,uint32_t *out)
{
    if (!out || index>=CUP_WEAPON_VALUES_COUNT || !valid_array(array))
        return 0;
    const unsigned char *p=array+HEADER_BYTES+WIDTH*index;
    *out=(uint32_t)p[0] | ((uint32_t)p[1]<<8) | ((uint32_t)p[2]<<16) | ((uint32_t)p[3]<<24);
    return 1;
}
