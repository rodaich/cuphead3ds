#ifndef CUPHEAD_TITLE_PRELOAD_NAMES_H
#define CUPHEAD_TITLE_PRELOAD_NAMES_H
#include "cuphead_start_preload.h"

typedef struct {
    const uint16_t *units;
    uint32_t length;
} CupAuthoredPreloadString;

typedef struct {
    uint32_t loader_tag,present,count;
    const CupAuthoredPreloadString *names;
} CupTitlePreloadRow;

typedef struct {
    CupAuthoredPreloadString scene;
    CupTitlePreloadRow rows[2]; /* Atlas then music; both must be verified. */
} CupTitlePreloadCatalog;
extern const CupTitlePreloadCatalog cup_original_title_preload_catalog;

typedef struct CupTitlePreloadNames {
    const struct CupTitlePreloadNames *owner;
    const CupTitlePreloadCatalog *catalog;
    unsigned char *arrays[2],*identity[2];
    uint32_t generation;
    uint8_t attempted,ready_mask;
} CupTitlePreloadNames;

/* The source compiler supplies the complete original dictionary proof for this
 * one scene key. Publish exact serialized strings/arrays (including empty
 * present arrays). Refuse other scene keys instead of simulating a miss. */
int cup_title_preload_names_open(CupTitlePreloadNames *,const CupTitlePreloadCatalog *);
/* Adopt arrays returned by the real scoped scene-database lookup. Present
 * rows keep the exact managed references and are never reconstructed from
 * the independent title catalog. Missing rows must be passed as null. */
int cup_title_preload_names_adopt(CupTitlePreloadNames *,const CupTitlePreloadCatalog *,
    unsigned char *atlas,unsigned char *music);
/* Publish only the exact closed loader's completed lookup. Do not query the
 * other bank out of order. Misses carry their genuine fresh empty array. */
int cup_title_preload_names_bind_row(CupTitlePreloadNames *,const CupTitlePreloadCatalog *,
    uint32_t loader,const unsigned char *scene,unsigned char *result);
int cup_title_preload_names_lookup(void *,uint32_t,const unsigned char *,unsigned char **);

/* Resolve the exact reference just read from this loader's authored array.
 * Equal text at different indices retains the original index. Arbitrary
 * matching strings and changed array entries cannot name a boot route. */
int cup_title_preload_names_ordinal(const CupTitlePreloadNames *,uint32_t loader,
    const unsigned char *key,uint32_t *ordinal);

#endif
