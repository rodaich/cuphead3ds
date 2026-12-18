#ifndef CUPHEAD_TITLE_PAGE_CATALOG_H
#define CUPHEAD_TITLE_PAGE_CATALOG_H
#include "cuphead_pica_page_catalog.h"
#include "cuphead_stage_sprite_pages.h"

typedef struct {
    uint32_t build_index,page_count,route_count;
    const CupPicaArchiveRow *pages;
    const CupPicaPageGeometryRow *geometry;
    const CupStageSpritePageRoute *routes;
} CupTitlePageCatalog;

extern const CupTitlePageCatalog cup_original_title_page_catalog;
#define CUP_TITLE_PAGE_ARCHIVE_SD "sdmc:/3ds/cuphead3ds/title/title-pages.bin"
#endif
