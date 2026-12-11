#ifndef CUPHEAD_BOOT_PREFAB_FIXUPS_H
#define CUPHEAD_BOOT_PREFAB_FIXUPS_H
#include "cuphead_prefab_reference_boot.h"

/* Source-bound clone-relative coordinates. Add these writes to the complete
 * private clone transaction before registration. This is not a complete
 * authored payload or runtime binding for the external audio prototype. */
typedef struct {
    uint32_t owner_count,component_count,receiver_component_index,activation_count;
    const CupPrefabReferenceSlot *slots;
    const CupPrefabReferenceFixup *writes;
} CupBootPrefabActivation;

extern const CupBootPrefabActivation cup_boot_prefab_activation;
#endif
