#include "cuphead_curse_weapon_array.h"
#include "cuphead_object_arena.h"

static uint32_t generation;
static int publishing;
static CupCurseWeaponSource source;
static void *source_context;
static unsigned char *array;

int cup_u_bind_curse_weapon_source(const CupCurseWeaponSourceABI *abi,CupCurseWeaponSource read,void *context)
{
    const uint32_t current=cup_rt_generation();
    if (!current || current==generation || publishing || !abi || !read ||
        abi->owner!=0x02000304u || abi->cctor!=0x06000887u || abi->field!=0x04001216u ||
        abi->rva_field!=0x0400576du || abi->initialize_site!=0x78823u || abi->publish_site!=0x78828u)
        return 0;
    generation=current;
    source=read;
    source_context=context;
    array=0;
    return 1;
}

int cup_u_publish_curse_weapon_array(void)
{
    const uint32_t current=cup_rt_generation();
    if (!current || current!=generation || !source || array || publishing)
        return 0;
    CupCurseWeaponBlob blob;
    blob.generation=blob.class_init_completed=blob.payload_bytes=0;
    /* Callback contract requires all exact source bytes on success, but
       initialize scratch storage so a provider bug cannot expose stack data. */
    for (uint32_t i=0;i<CUP_CURSE_WEAPON_PAYLOAD_BYTES;++i)
        ((volatile unsigned char *)blob.little_endian)[i]=0;
    publishing=1;
    const int ok=source(source_context,&blob);
    publishing=0;
    if (ok!=1 || cup_rt_generation()!=current || blob.generation!=current ||
        blob.class_init_completed!=1 || blob.payload_bytes!=CUP_CURSE_WEAPON_PAYLOAD_BYTES)
        return 0;
    unsigned char *candidate=cup_rt_new_array(CUP_CURSE_WEAPON_ARRAY_TAG,CUP_CURSE_WEAPON_COUNT,4u);
    if (!candidate)
        return 0;
    unsigned char *first=cup_rt_array_element(candidate,CUP_CURSE_WEAPON_ARRAY_TAG,0);
    if (!first) /* Allocator just proved exact shape; inconsistency is fatal. */
        __builtin_trap();
    for (uint32_t i=0;i<CUP_CURSE_WEAPON_PAYLOAD_BYTES;++i)
        first[i]=blob.little_endian[i];
    array=candidate;
    return 1;
}

static int canonical(const unsigned char *value)
{
    return value && value==array && generation && generation==cup_rt_generation() &&
        !publishing && cup_rt_matches_payload(value,CUP_CURSE_WEAPON_ARRAY_TAG,8u+CUP_CURSE_WEAPON_PAYLOAD_BYTES) &&
        value[0]==CUP_CURSE_WEAPON_COUNT && !value[1] && !value[2] && !value[3] &&
        value[4]==4u && !value[5] && !value[6] && !value[7];
}

int cup_u_read_curse_weapon_array(unsigned char **out)
{
    if (!out || !canonical(array))
        return 0;
    *out=array;
    return 1;
}

int cup_u_curse_weapon_array_length(const unsigned char *value,uint32_t *out)
{
    if (!out || !canonical(value))
        return 0;
    *out=CUP_CURSE_WEAPON_COUNT;
    return 1;
}

int cup_u_curse_weapon_array_element(const unsigned char *value,uint32_t index,uint32_t *out)
{
    if (!out || index>=CUP_CURSE_WEAPON_COUNT || !canonical(value))
        return 0;
    const unsigned char *p=value+8u+index*4u;
    *out=(uint32_t)p[0] | ((uint32_t)p[1]<<8) | ((uint32_t)p[2]<<16) | ((uint32_t)p[3]<<24);
    return 1;
}
