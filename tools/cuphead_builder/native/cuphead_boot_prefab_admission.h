#ifndef CUPHEAD_BOOT_PREFAB_ADMISSION_H
#define CUPHEAD_BOOT_PREFAB_ADMISSION_H

#include "cuphead_boot_prefab_fixups.h"
#include "cuphead_boot_prefab_awake.h"
#include "cuphead_prefab_materialize.h"

/* Called with the exact freshly materialized private source clone, after its
 * authenticated state is restored. The exclusion row vector is supplied by
 * the source-backed loader and has no default. Does not execute Awake. */
int cup_u_boot_prefab_admit_clone(uint32_t generation,uint32_t allocation_checkpoint,
    const CupBootPrefabActivation *source,uint32_t owner_payload_size,
    const CupPrefabComponentSpec *expected,
    unsigned char *const *owners,uint32_t owner_count,
    unsigned char *const *components,uint32_t component_count,
    const uint8_t *excluded_by_dontsave,uint32_t exclusion_count,
    unsigned char **receiver_out);

/* Private generated entry with the verified source ABI and receiver index. */
int cup_boot_prefab_admit_source_clone(uint32_t generation,uint32_t allocation_checkpoint,
    unsigned char *const *owners,uint32_t owner_count,
    unsigned char *const *components,uint32_t component_count,
    const uint8_t *excluded_by_dontsave,uint32_t exclusion_count,
    unsigned char **receiver_out);

typedef int (*CupBootCloneInvokeCuphead)(void *,unsigned char *);
typedef int (*CupBootCloneLifecycle)(void *,uint32_t,unsigned char *,
    unsigned char *const *,uint32_t,unsigned char *const *,uint32_t,
    CupBootCloneInvokeCuphead,void *);

typedef struct {
    unsigned char *noise_prototype;
    CupBootNoiseInstantiate instantiate_noise;
    void *noise_context;
    CupBootSettingsGetData get_settings;
    void *settings_context;
    /* Live Unity activation dispatcher, not a presumed cross-object Awake
     * order. It must execute all eligible original callbacks (including the
     * renderer) and invoke the private Cuphead entry exactly once, in place.
     * Both callback and ticket are borrowed for this synchronous call only. */
    CupBootCloneLifecycle dispatch_lifecycle;
    void *lifecycle_context;
} CupBootCloneAwakeServices;

/* Private generated continuation, only when full original Awake was
 * translated. The loader must authenticate and restore the full clone
 * before invoking it. A failed callback may already have changed Unity
 * state; the enclosing Resources operation must treat failure as terminal. */
int cup_boot_prefab_awake_source_clone(uint32_t generation,uint32_t allocation_checkpoint,
    unsigned char *const *owners,uint32_t owner_count,
    unsigned char *const *components,uint32_t component_count,
    const uint8_t *excluded_by_dontsave,uint32_t exclusion_count,
    const CupBootCloneAwakeServices *,unsigned char **receiver_out);

#endif
