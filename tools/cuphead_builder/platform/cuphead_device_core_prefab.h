#ifndef CUPHEAD_DEVICE_CORE_PREFAB_H
#define CUPHEAD_DEVICE_CORE_PREFAB_H

#include "cuphead_boot_asset_databases.h"
#include "cuphead_boot_prefab_lifecycle.h"
#include "cuphead_boot_prefab_resource_provider.h"

typedef struct {
    CupBootPrefabResourceServices source;
    const CupBootActivationPlan *activation;
    CupBootOrderedAwakeServices ordered;
    CupBootInvokeLifecycle on_enable;
} CupDeviceCorePrefabServices;

typedef struct CupDeviceCorePrefab {
    const struct CupDeviceCorePrefab *owner;
    CupDeviceCorePrefabServices engine;
    CupBootAssetDatabaseBank databases;
    unsigned char *const *prepared_owners,*const *prepared_components;
    uint32_t owner_count,component_count,generation;
    uint8_t attempted,busy,failed;
} CupDeviceCorePrefab;

/* Bind only the generated original resource and verified activation plan.
 * The engine restores non-database state and supplies exact callbacks for
 * the other observed messages. Caller keeps state/plan resident until
 * arena teardown. A failed clone is terminal for this startup owner. */
int cup_device_core_prefab_bind(CupDeviceCorePrefab *,uint32_t,const CupDeviceCorePrefabServices *);

#endif
