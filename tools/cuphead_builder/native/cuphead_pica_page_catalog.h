#ifndef CUPHEAD_PICA_PAGE_CATALOG_H
#define CUPHEAD_PICA_PAGE_CATALOG_H
#include "cuphead_pica_page_residency.h"

typedef struct {
    CupPicaPageKey key;
    uint32_t width,height,offset,bytes;
    unsigned char digest[32];
} CupPicaArchiveRow;
/* Private builder catalog alongside, never in place of, CupPicaArchiveRow.
 * Pixel-edge coordinates are from decoded original scanlines. No Unity UV
 * origin, filter, wrapping, or GPU texture orientation is implied. */
typedef struct {
    CupPicaPageKey key;
    uint32_t texture_size[2],source_rect[4],core_rect[4];
    uint32_t halo,clipped_halo_lrtb[4];
} CupPicaPageGeometryRow;
#endif
