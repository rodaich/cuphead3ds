#ifndef CUPHEAD_TITLE_BUNDLE_CATALOG_H
#define CUPHEAD_TITLE_BUNDLE_CATALOG_H
#include <stdint.h>

typedef struct {
    const uint16_t *key;
    const char *bundle,*cab;
    uint64_t path_id_bits;
    uint32_t key_units,bytes,location;
    unsigned char digest[32];
} CupTitleBundleRow;

typedef struct {
    const CupTitleBundleRow *rows;
    uint32_t loader_tag,count;
} CupTitleBundleBank;

typedef struct {
    CupTitleBundleBank banks[2]; /* SpriteAtlas, AudioClip, in serialized order. */
} CupTitleBundleCatalog;

extern const CupTitleBundleCatalog cup_original_title_bundles;

#endif
