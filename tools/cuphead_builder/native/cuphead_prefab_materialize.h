#ifndef CUPHEAD_PREFAB_MATERIALIZE_H
#define CUPHEAD_PREFAB_MATERIALIZE_H

#include "cuphead_unity_objects.h"
#include "cuphead_prefab_reference_boot.h"
#include "cuphead_boot_prefab_canvas.h"

typedef struct {
    uint32_t payload_bytes, parent_owner_index, active_self, transform_kind, layer;
    CupTransformPoseWords local_pose;
} CupPrefabOwnerSpec;

typedef struct {
    uint32_t owner_index, exact_native_tag, payload_bytes;
} CupPrefabComponentSpec;

enum { CUP_PREFAB_BOOL = 1, CUP_PREFAB_I32 = 2, CUP_PREFAB_F32 = 3 };
typedef struct {
    uint32_t source_tag, source_payload_bytes, offset, kind;
} CupPrefabScalarSlot;
typedef struct {
    uint32_t source_index, slot_index, bits;
} CupPrefabScalarWrite;

/* Only exact independently verified serialized field slots may be supplied.
 * Managed ClassDef scalar writes and same-clone fixups are committed together,
 * before any Unity wrapper registration. Values are raw little-endian words,
 * except Boolean requires a canonical 0/1. No default fields are fabricated. */
int cup_u_materialize_prefab_with_authored_state(uint32_t expected_generation,
    const CupPrefabOwnerSpec *, uint32_t, const CupPrefabComponentSpec *, uint32_t,
    const CupPrefabReferenceSlot *, uint32_t, const CupPrefabReferenceFixup *, uint32_t,
    const CupPrefabScalarSlot *, uint32_t, const CupPrefabScalarWrite *, uint32_t,
    unsigned char **owner_handles, unsigned char **component_handles);

/* Native structural transaction for an already verified scene plan.
 * Unlike prefab registration, several independent roots are allowed and
 * their number must match exactly. Same-batch references can cross roots.
 * This does not publish scene membership or run authored lifecycle methods. */
int cup_u_materialize_scene_forest(uint32_t expected_generation,
    const CupPrefabOwnerSpec *, uint32_t, const CupPrefabComponentSpec *, uint32_t, uint32_t expected_roots,
    const CupPrefabReferenceSlot *, uint32_t, const CupPrefabReferenceFixup *, uint32_t,
    const CupPrefabScalarSlot *, uint32_t, const CupPrefabScalarWrite *, uint32_t,
    unsigned char **owner_handles, unsigned char **component_handles);

/* Variant for private scene sources that have already interned their names.
 * owner_names, when supplied, is a full owner_count vector in forest order. */
int cup_u_materialize_scene_forest_with_names(uint32_t expected_generation,
    const CupPrefabOwnerSpec *,uint32_t,const CupPrefabComponentSpec *,uint32_t,uint32_t expected_roots,
    const CupPrefabReferenceSlot *,uint32_t,const CupPrefabReferenceFixup *,uint32_t,
    const CupPrefabScalarSlot *,uint32_t,const CupPrefabScalarWrite *,uint32_t,
    const unsigned char *const *owner_names,unsigned char **owners,unsigned char **components);

/* Exact native Canvas state is written inside the fresh-object transaction.
 * Each Canvas must have exactly one authored row, and each optional Camera
 * reference must point at an exact Camera member of the same fresh clone. */
int cup_u_materialize_scene_forest_with_canvas(uint32_t expected_generation,
    const CupPrefabOwnerSpec *,uint32_t,const CupPrefabComponentSpec *,uint32_t,uint32_t expected_roots,
    const CupPrefabReferenceSlot *,uint32_t,const CupPrefabReferenceFixup *,uint32_t,
    const CupPrefabScalarSlot *,uint32_t,const CupPrefabScalarWrite *,uint32_t,
    const unsigned char *const *owner_names,const CupBootCanvasViewRow *,uint32_t canvas_count,
    unsigned char **owners,unsigned char **components);

/* Boot-source variant also commits authored RectTransform words during the
 * same registry transaction, with one optional row pointer per owner. */
int cup_u_materialize_original_boot_structure(uint32_t expected_generation,
    const CupPrefabOwnerSpec *,uint32_t,const CupPrefabComponentSpec *,uint32_t,uint32_t,
    const CupPrefabReferenceSlot *,uint32_t,const CupPrefabReferenceFixup *,uint32_t,
    const CupPrefabScalarSlot *,uint32_t,const CupPrefabScalarWrite *,uint32_t,
    const unsigned char *const *,const CupBootCanvasViewRow *,uint32_t,
    const CupRectAuthoredWords *const *,const CupBootCanvasCatalog *,unsigned char **,unsigned char **);

/* Prepare only already source-verified rows resolved by the trusted loader to
 * its exact native type IDs and production payload sizes. Owners are parent
 * first; components are in authored order, grouped by owner; each needs one
 * exact native Transform component. Outputs are exclusive caller buffers of
 * owner_count and component_count pointers; unchanged on rejection. No scene
 * admission, names, field fixups, or managed lifecycle are implied. */
int cup_u_materialize_prefab_structure(uint32_t expected_generation,
    const CupPrefabOwnerSpec *owners, uint32_t owner_count,
    const CupPrefabComponentSpec *components, uint32_t component_count,
    unsigned char **owner_handles, unsigned char **component_handles);

/* Same materialization, with exact managed reference fields initialized before
 * registration. Fixup indices address owners first, then components, with
 * UINT32_MAX an explicit null target only. No external object may be linked.
 * Any rejection leaves registry, arena allocations and output handles intact.
 * The trusted installer owns plan completeness; this performs no lifecycle. */
int cup_u_materialize_prefab_with_fixups(uint32_t expected_generation,
    const CupPrefabOwnerSpec *owners, uint32_t owner_count,
    const CupPrefabComponentSpec *components, uint32_t component_count,
    const CupPrefabReferenceSlot *slots, uint32_t slot_count,
    const CupPrefabReferenceFixup *fixups, uint32_t fixup_count,
    unsigned char **owner_handles, unsigned char **component_handles);

#endif
