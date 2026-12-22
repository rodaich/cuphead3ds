#ifndef CUPHEAD_BOOT_ASSET_DATABASES_H
#define CUPHEAD_BOOT_ASSET_DATABASES_H

#include "cuphead_title_preload_names.h"

#define CUP_BOOT_ASSET_DATABASE_LIMIT 8u
#define CUP_BOOT_ASSET_LOADER_COUNT 4u
#define CUP_BOOT_SCENE_DATABASE UINT32_C(0x020003b0)
#define CUP_BOOT_LOCATION_DATABASE UINT32_C(0x020003a9)
#define CUP_BOOT_SCENE_MAPPING UINT32_C(0x020003b1)
#define CUP_BOOT_SCENE_MAPPING_ARRAY UINT32_C(0x02dfffed)
#define CUP_BOOT_BUNDLE_LOADER UINT32_C(0x020003a1)
#define CUP_BOOT_DATABASE_NULL UINT32_MAX

typedef struct {
    uint32_t count;
    const CupAuthoredPreloadString *strings;
} CupBootDatabaseStrings;

typedef struct {
    CupAuthoredPreloadString scene;
    CupBootDatabaseStrings assets;
} CupBootDatabaseScene;

typedef struct {
    uint32_t tag;
    /* Scene DB: original persistent and DLC persistent arrays. Location
     * DB: the original dlcAssetNames array in first. */
    CupBootDatabaseStrings first,second;
    uint32_t scene_count;
    const CupBootDatabaseScene *scenes;
} CupBootDatabaseSource;

typedef struct {
    uint32_t index,tag,payload_bytes,first,second;
} CupBootAssetDbFixup;

typedef struct {
    uint32_t component_count,count;
    const CupBootDatabaseSource *databases;
    CupBootAssetDbFixup loaders[CUP_BOOT_ASSET_LOADER_COUNT];
} CupBootAssetDatabaseCatalog;

/* Only generated from original prefab PPtrs and exact Unity 2017 DB schemas.
 * Each database row denotes one serialized identity irrespective of aliases. */
extern const CupBootAssetDatabaseCatalog cup_original_boot_asset_databases;

typedef struct CupBootAssetDatabaseBank {
    const struct CupBootAssetDatabaseBank *owner;
    uint32_t generation;
    unsigned char *objects[CUP_BOOT_ASSET_DATABASE_LIMIT];
    uint8_t attempted;
} CupBootAssetDatabaseBank;

/* Call from original CupheadCore clone restore, before registration/Awake.
 * Initializes all authored arrays but not the lazily constructed managed
 * Dictionary/HashSet caches. Null PPtrs remain null; all clone references
 * to a shared ScriptableObject retain the same live identity. No lifecycle. */
int cup_boot_asset_databases_restore(CupBootAssetDatabaseBank *,uint32_t,
    unsigned char *const *,uint32_t);

#endif
