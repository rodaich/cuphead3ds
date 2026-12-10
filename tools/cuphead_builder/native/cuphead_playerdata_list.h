#ifndef CUPHEAD_PLAYERDATA_LIST_H
#define CUPHEAD_PLAYERDATA_LIST_H

#include "cuphead_save_slot_array.h"
#include <stdint.h>

enum CupPlayerDataListType {
    CUP_PLAYERDATA_LIST_ZONE = 1,
    CUP_PLAYERDATA_LIST_INT32 = 2,
    CUP_PLAYERDATA_LIST_WEAPON = 3,
    CUP_PLAYERDATA_LIST_SUPER = 4,
    CUP_PLAYERDATA_LIST_CHARM = 5
};

#define CUP_PLAYERDATA_ZONE_LIST_TAG UINT32_C(0x02b00003)
#define CUP_PLAYERDATA_INT32_LIST_TAG UINT32_C(0x02b00004)
#define CUP_PLAYERDATA_WEAPON_LIST_TAG UINT32_C(0x02b00005)
#define CUP_PLAYERDATA_SUPER_LIST_TAG UINT32_C(0x02b00006)
#define CUP_PLAYERDATA_CHARM_LIST_TAG UINT32_C(0x02b00007)
#define CUP_PLAYERDATA_WEAPON_ARRAY_TAG UINT32_C(0x02e00009)
#define CUP_PLAYERDATA_SUPER_ARRAY_TAG UINT32_C(0x02e0000a)
#define CUP_PLAYERDATA_CHARM_ARRAY_TAG UINT32_C(0x02e0000b)
#define CUP_PLAYERDATA_ZONE_ARRAY_TAG UINT32_C(0x02e00008)
#define CUP_PLAYERDATA_INT32_ARRAY_TAG CUP_PLAYERDATA_PUZZLE_ARRAY_TAG

/* Project canonical ARM32 payload, not an offset claim about Mono's heap. */
#define CUP_PLAYERDATA_LIST_ITEMS 0u
#define CUP_PLAYERDATA_LIST_SIZE 4u
#define CUP_PLAYERDATA_LIST_VERSION 8u
#define CUP_PLAYERDATA_LIST_BYTES 12u

/* Binding these replacements requires prior exact signed metadata and method
 * proof for the desired closed type. No managed exception dispatch or general
 * List<T> ABI is provided. The arena is single-threaded. */

/* Mono .cctor: publish this closed type's readonly empty value array once per
 * arena generation. OOM/refusal does not publish a static. */
int cup_u_init_playerdata_list_class(enum CupPlayerDataListType type);
/* Mono .ctor: on a freshly allocated zeroed exact-type payload, copy that
 * static into _items, preserving the CLR-initialized zero size and version. */
int cup_u_construct_playerdata_list(enum CupPlayerDataListType type, unsigned char *list);
/* AOT newobj convenience adapter. Type init precedes object allocation. */
unsigned char *cup_u_new_playerdata_list(enum CupPlayerDataListType type);
/* Fixed ABI entry points selected only by the exact AOT admission rule. */
unsigned char *cup_u_new_playerdata_zone_list(void);
unsigned char *cup_u_new_playerdata_int32_list(void);
unsigned char *cup_u_new_playerdata_weapon_list(void);
unsigned char *cup_u_new_playerdata_super_list(void);
unsigned char *cup_u_new_playerdata_charm_list(void);

/* Inventory Weapon Add only: exact first growth 0 -> 4 and ordered append
 * while backing has space. Refusal/OOM leaves the list unchanged. Other
 * types, repeat growth, Remove and managed exceptions are not admitted. */
int cup_u_playerdata_weapon_list_add(unsigned char *list, uint32_t enum_bits);

/* Exact closed Int32 List operations for the authenticated PlayerData
 * puzzle sites. Only capacities 0/4/8 are admitted, no RNG or managed
 * exception dispatch. Invalid/OOM returns 0 without mutating the list or
 * the output; a successful Remove miss writes 0 and does not change version. */
int cup_u_playerdata_int32_list_add(unsigned char *list, uint32_t bits);
int cup_u_playerdata_int32_list_count(const unsigned char *list, uint32_t *count);
int cup_u_playerdata_int32_list_get_item(const unsigned char *list, uint32_t index_bits,
                                        uint32_t *bits);
int cup_u_playerdata_int32_list_remove(unsigned char *list, uint32_t bits, uint32_t *removed);

typedef struct {
    const unsigned char *items;
    uint32_t size, version;
} CupPlayerDataListInitialState;

/* Proof of constructed, unmodified state; failed reads do not change *out. */
int cup_u_read_initial_playerdata_list(enum CupPlayerDataListType type,
    const unsigned char *list, CupPlayerDataListInitialState *out);

#endif
