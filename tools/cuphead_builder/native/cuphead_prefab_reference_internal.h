#ifndef CUPHEAD_PREFAB_REFERENCE_INTERNAL_H
#define CUPHEAD_PREFAB_REFERENCE_INTERNAL_H

#include "cuphead_prefab_reference_boot.h"

/* Internal only: the caller has attested each member's exact unique object,
 * tag/size, and one prefab membership (registered or a private fresh batch).
 * Does not read the registry. Entire fixup set is preflighted before a write. */
int cup_u_apply_verified_prefab_slots(uint32_t generation,
    const CupPrefabReferenceMember *members, uint32_t member_count,
    const CupPrefabReferenceSlot *slots, uint32_t slot_count,
    const CupPrefabReferenceFixup *fixups, uint32_t fixup_count);

#endif
