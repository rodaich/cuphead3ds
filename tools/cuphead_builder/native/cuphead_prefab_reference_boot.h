#ifndef CUPHEAD_PREFAB_REFERENCE_BOOT_H
#define CUPHEAD_PREFAB_REFERENCE_BOOT_H

#include <stdint.h>

/* The loader supplies exact wrapper membership for one cloned prefab and its
 * generation. Tags, sizes, slots and target selection come from the separately
 * verified payload layout and serialized plan; this API does not infer them. */
typedef struct {
    unsigned char *object;
    const unsigned char *owner, *owner_transform;
    uint32_t tag, payload_bytes;
} CupPrefabReferenceMember;

typedef struct {
    uint32_t source_tag, source_payload_bytes, offset, target_tag;
} CupPrefabReferenceSlot;

typedef struct {
    uint32_t source_index, slot_index, target_index; /* UINT32_MAX means explicit null */
} CupPrefabReferenceFixup;

/* Single-threaded. A rejected batch modifies no object. Existing registered
 * ownership is checked but never changed. Input storage may be reused after
 * the call. No lifecycle, assets, or unresolved reference policy is provided. */
int cup_u_publish_prefab_reference_fixups(
    uint32_t generation, const unsigned char *instance_root_transform,
    const CupPrefabReferenceMember *members, uint32_t member_count,
    const CupPrefabReferenceSlot *slots, uint32_t slot_count,
    const CupPrefabReferenceFixup *fixups, uint32_t fixup_count);

#endif
