#ifndef CUPHEAD_BOOT_PREFAB_STRUCTURE_H
#define CUPHEAD_BOOT_PREFAB_STRUCTURE_H
#include "cuphead_boot_prefab_fixups.h"
#include "cuphead_boot_prefab_spatial.h"
#include "cuphead_prefab_materialize.h"

typedef struct {
    const CupBootPrefabSpatial *spatial;
    const uint16_t *name_units;
    uint32_t spatial_count,name_count,owner_payload_bytes;
    const CupBootPrefabActivation *activation;
    const CupPrefabComponentSpec *components;
    uint32_t component_count;
    const CupPrefabReferenceSlot *extra_slots;
    uint32_t extra_slot_count;
    const CupPrefabReferenceFixup *extra_fixups;
    uint32_t extra_fixup_count;
    const CupPrefabScalarSlot *scalar_slots;
    uint32_t scalar_slot_count;
    const CupPrefabScalarWrite *scalar_writes;
    uint32_t scalar_write_count;
    const CupBootCanvasViewRow *canvas;
    uint32_t canvas_count;
    const CupBootCanvasCatalog *ui_catalog;
} CupBootPrefabStructurePlan;

/* Uses the same private source's independently validated component sizes and
 * writes. Combines the local TRS, names and activation references before
 * native wrapper registration. This is not clone admission: unresolved
 * engine tag/layout state, external objects and lifecycle are separate. */
int cup_u_boot_prefab_materialize_structure(uint32_t generation,const CupBootPrefabStructurePlan *,
    unsigned char **owners,unsigned char **components);

#endif
