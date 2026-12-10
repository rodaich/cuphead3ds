#ifndef CUPHEAD_WEAPON_VALUES_H
#define CUPHEAD_WEAPON_VALUES_H
#include <stdint.h>

#define CUP_WEAPON_TYPE_TOKEN UINT32_C(0x02000357)
#define CUP_WEAPON_VALUES_ARRAY_TAG UINT32_C(0x02e0000e)
#define CUP_WEAPON_VALUES_COUNT UINT32_C(24)

typedef struct {
    uint32_t generation,enum_type,element_cli_type,count;
    const uint32_t *words;
} CupWeaponValuesABI;

/* Supplied only by the same-image, raw-linked metadata verifier and private
 * bootstrap. Exact signed CLI Int32 storage; order is unsigned CLR bits
 * and repeated constants are retained, not deduplicated. */
int cup_u_bind_weapon_values(const CupWeaponValuesABI *abi);
/* Independent checked managed enum array for every Enum.GetValues call. */
unsigned char *cup_u_clone_weapon_values(void);
int cup_u_weapon_values_length(const unsigned char *array,uint32_t *out);
int cup_u_weapon_values_element(const unsigned char *array,uint32_t index,uint32_t *out);

#endif
