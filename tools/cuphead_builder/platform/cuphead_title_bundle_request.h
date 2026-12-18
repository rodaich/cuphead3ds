#ifndef CUPHEAD_TITLE_BUNDLE_REQUEST_H
#define CUPHEAD_TITLE_BUNDLE_REQUEST_H

#include "cuphead_title_bundle_file.h"
#include "cuphead_title_preload_names.h"

typedef struct {
    const CupTitleBundleRow *row;
    uint32_t loader,ordinal,generation;
} CupTitleBundleRequest;

/* Join the current original preload key and exact None AssetOption to the
 * authored ordinal, keeping duplicate text and DLC location intact. This
 * selects a route; it does not implement original LoadAsset or emit its IEnumerator. */
int cup_title_bundle_resolve_request(const CupTitlePreloadNames *,const CupTitleBundleCatalog *,
    uint32_t loader,const unsigned char *key,const unsigned char *option,CupTitleBundleRequest *);

#endif
