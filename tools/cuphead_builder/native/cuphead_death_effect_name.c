#include "cuphead_death_effect_name.h"
#include "cuphead_death_effect_instantiate.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_name_internal.h"
#include "cuphead_unity_objects.h"

enum { NAME_UNITS=1024, SUFFIX_UNITS=7 };
static const uint16_t suffix[SUFFIX_UNITS]={'(','C','l','o','n','e',')'};

int cup_u_read_death_effect_name(const unsigned char *effect,unsigned char **out)
{
    unsigned char *owner=0;
    const unsigned char *name=0;
    uint32_t size;
    if (!out || cup_rt_typeof(effect)!=CUP_DEATH_EFFECT_COMPONENT ||
        !cup_u_read_component_gameobject(effect,&owner) || !cup_u_read_named_gameobject(owner,&name) ||
        !cup_rt_string_length(name,&size))
        return 0;
    *out=(unsigned char *)name;
    return 1;
}

int cup_u_replace_death_effect_clone_suffix(const unsigned char *name,const unsigned char *literal,
                                            const unsigned char *empty,unsigned char **result)
{
    uint32_t size,search,replace;
    if (!result || !cup_rt_string_length(name,&size) || size>NAME_UNITS ||
        !cup_rt_string_length(literal,&search) || search!=SUFFIX_UNITS ||
        !cup_rt_string_length(empty,&replace) || replace)
        return 0;
    for (uint32_t i=0;i<SUFFIX_UNITS;++i) {
        uint16_t unit;
        if (!cup_rt_string_char_at(literal,i,&unit) || unit!=suffix[i])
            return 0;
    }
    uint16_t units[NAME_UNITS];
    if (!cup_rt_copy_string_units(name,units,size))
        return 0;
    uint32_t dest=0;
    for (uint32_t i=0;i<size;) {
        uint32_t matched=0;
        if (size-i>=SUFFIX_UNITS)
            while (matched<SUFFIX_UNITS && units[i+matched]==suffix[matched])
                ++matched;
        if (matched==SUFFIX_UNITS)
            i+=SUFFIX_UNITS;
        else
            units[dest++]=units[i++];
    }
    if (dest==size) {
        *result=(unsigned char *)name;
        return 1;
    }
    unsigned char *replacement=cup_rt_intern_string(units,dest);
    if (!replacement)
        return 0;
    *result=replacement;
    return 1;
}

int cup_u_set_death_effect_name(const unsigned char *effect,const unsigned char *name)
{
    uint32_t length;
    return cup_rt_string_length(name,&length) && cup_u_commit_death_effect_object_name(effect,name);
}
