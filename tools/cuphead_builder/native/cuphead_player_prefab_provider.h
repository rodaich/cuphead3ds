#ifndef CUPHEAD_PLAYER_PREFAB_PROVIDER_H
#define CUPHEAD_PLAYER_PREFAB_PROVIDER_H

#include "cuphead_prefab_materialize.h"

typedef struct {
    const CupPrefabOwnerSpec *owners;
    const CupPrefabComponentSpec *components;
    const CupPrefabReferenceSlot *slots;
    const CupPrefabReferenceFixup *fixups;
    uint32_t owner_count, component_count, slot_count, fixup_count;
    uint32_t actor_component_index;
    const CupPrefabScalarSlot *scalars;
    const CupPrefabScalarWrite *writes;
    uint32_t scalar_count, write_count;
} CupPlayerPrefabPlan;

typedef struct {
    uint32_t generation;
    const CupPlayerPrefabPlan *plan;
    unsigned char *const *owners;
    unsigned char *const *components;
} CupPlayerPrefabInstance;

typedef struct {
    /* Validate the complete immutable original plan, including admission
       eligibility and availability of exact managed callbacks. No allocation,
       scene publication, or lifecycle may take place in this callback. The
       plan and all arrays are borrowed until the synchronous call ends. */
    int (*preflight)(void *, const unsigned char *, uint32_t, uint32_t,
                     const CupPlayerPrefabPlan **);
    /* Restore all remaining serialized state (including authoritative
       external links, enabled states and engine payloads) before scene entry. */
    int (*restore_authored_state)(void *, const CupPlayerPrefabInstance *);
    /* Publish real scene membership, not merely Unity-object registration. */
    int (*admit_scene)(void *, const CupPlayerPrefabInstance *);
    /* Invoke original synchronous callbacks where required by authored
       activity, after the entire graph is fixed and scene-visible. */
    int (*run_original_lifecycle)(void *, const CupPlayerPrefabInstance *);
} CupPlayerPrefabServices;

/* Bind once for the current arena. Exact source asset enrollment is still
 * performed separately by the original-resource loader. No fallback sources
 * or no-op services. After a side-effecting error, reject further clones in
 * this generation; the caller must stop startup. */
int cup_u_bind_player_prefab_services(uint32_t generation,
                                      const CupPlayerPrefabServices *services, void *context);

#endif
