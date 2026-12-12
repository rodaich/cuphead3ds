#ifndef CUPHEAD_BOOT_PREFAB_ABI_H
#define CUPHEAD_BOOT_PREFAB_ABI_H
#include "cuphead_prefab_materialize.h"

/* Private generated rows, in the original owner and wrapper order. These
 * symbols are intentionally absent unless all component ABI rows resolved.
 * They contain no authenticated instance field values or lifecycle status. */
extern const CupPrefabComponentSpec cup_boot_prefab_component_abi[];
extern const uint32_t cup_boot_prefab_component_abi_count;
extern const uint32_t cup_boot_prefab_gameobject_size;
/* Optional source-verified subset, never default state or lifecycle proof. */
extern const CupPrefabScalarSlot cup_boot_prefab_ui_scalar_slots[];
extern const CupPrefabScalarWrite cup_boot_prefab_ui_scalar_writes[];
extern const uint32_t cup_boot_prefab_ui_scalar_slot_count;
extern const uint32_t cup_boot_prefab_ui_scalar_write_count;
extern const CupPrefabReferenceSlot cup_boot_prefab_ui_ref_slots[];
extern const CupPrefabReferenceFixup cup_boot_prefab_ui_ref_writes[];
extern const uint32_t cup_boot_prefab_ui_ref_slot_count;
extern const uint32_t cup_boot_prefab_ui_ref_write_count;
/* Private symbol emitted only with complete authenticated component ABI and
 * matched stock rows. Structural only: no Awake or scene admission. */
int cup_boot_prefab_materialize_source_structure(uint32_t,
    unsigned char **,uint32_t,unsigned char **,uint32_t);
/* Native header state, sourced separately from the managed payload ABI. */
int cup_boot_prefab_restore_source_behaviours(uint32_t,unsigned char *const *,uint32_t);

#endif
