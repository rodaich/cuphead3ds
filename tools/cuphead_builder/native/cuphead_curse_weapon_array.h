#ifndef CUPHEAD_CURSE_WEAPON_ARRAY_H
#define CUPHEAD_CURSE_WEAPON_ARRAY_H
#include <stdint.h>

#define CUP_CURSE_WEAPON_ARRAY_TAG UINT32_C(0x02e0000d)
#define CUP_CURSE_WEAPON_COUNT UINT32_C(9)
#define CUP_CURSE_WEAPON_PAYLOAD_BYTES UINT32_C(36)

typedef struct {
    uint32_t owner,cctor,field,rva_field,initialize_site,publish_site;
} CupCurseWeaponSourceABI;
typedef struct {
    uint32_t generation,class_init_completed,payload_bytes;
    unsigned char little_endian[CUP_CURSE_WEAPON_PAYLOAD_BYTES];
} CupCurseWeaponBlob;
typedef int (*CupCurseWeaponSource)(void *context,CupCurseWeaponBlob *out);

/* Bind the private authenticated source once per arena generation. The
 * source attests completed original class initialization and reads the exact
 * RVA blob. No initializer is called by a read and there is no fallback. */
int cup_u_bind_curse_weapon_source(const CupCurseWeaponSourceABI *,CupCurseWeaponSource,void *context);
/* Called explicitly only after the original class initialization. */
int cup_u_publish_curse_weapon_array(void);
int cup_u_read_curse_weapon_array(unsigned char **out);
int cup_u_curse_weapon_array_length(const unsigned char *array,uint32_t *out);
/* Returns the exact signed Int32 bits, without arithmetic or RNG. */
int cup_u_curse_weapon_array_element(const unsigned char *array,uint32_t index,uint32_t *out);

#endif
