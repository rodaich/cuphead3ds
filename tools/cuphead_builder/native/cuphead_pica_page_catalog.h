#ifndef CUPHEAD_PICA_PAGE_CATALOG_H
#define CUPHEAD_PICA_PAGE_CATALOG_H
#include "cuphead_pica_page_residency.h"

typedef struct {
    CupPicaPageKey key;
    uint32_t width,height,offset,bytes;
    unsigned char digest[32];
} CupPicaArchiveRow;
#endif
