#ifndef CUPHEAD_WEAPON_DICTIONARY_H
#define CUPHEAD_WEAPON_DICTIONARY_H
#include <stdint.h>
#define CUP_WEAPON_DICTIONARY_TAG UINT32_C(0x02b0001d)

/* Exact WeaponPrefabs closed Dictionary<Weapon,AbstractLevelWeapon> subset.
 * Signed Weapon bits are compared exactly. Resolver must prove the nested
 * weapon's real derived CLR type, and wrappers retain identity after Unity
 * destruction. Missing keys and invalid actions fail without producing a
 * substitute value. CLR exception dispatch is not implemented here. */
typedef int (*CupWeaponDictionaryType)(uint32_t);
unsigned char *cup_u_new_weapon_dictionary(void);
int cup_u_weapon_dictionary_get(const unsigned char *dict,uint32_t key,
                                CupWeaponDictionaryType accepts,unsigned char **out);
int cup_u_weapon_dictionary_set(unsigned char *dict,uint32_t key,
                                CupWeaponDictionaryType accepts,unsigned char *value);
#endif
