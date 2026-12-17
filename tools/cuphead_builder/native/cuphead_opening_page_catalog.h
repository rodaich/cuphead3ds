#ifndef CUPHEAD_OPENING_PAGE_CATALOG_H
#define CUPHEAD_OPENING_PAGE_CATALOG_H
#include "cuphead_pica_page_catalog.h"
#include "cuphead_stage_sprite_pages.h"

/* Private static source-verified scene-0 inventory, not a command list.
 * Zero pages does not attest that any live camera pass is clear-only. */
typedef struct {
    uint32_t build_index,page_count,route_count;
    const CupPicaArchiveRow *pages;
    const CupPicaPageGeometryRow *geometry;
    const CupStageSpritePageRoute *routes;
} CupOpeningPageCatalog;
extern const CupOpeningPageCatalog cup_original_boot_page_catalog;
#endif
