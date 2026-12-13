#ifndef CUPHEAD_START_FX_PICA_H
#define CUPHEAD_START_FX_PICA_H
#include "cuphead_pica_page_archive.h"
#define CUP_START_FX_PAGE_NAMESPACE UINT32_C(0x46584331)

/* Builder-proven, private data ordered by exact original Texture2D ordinal.
   Every row is a complete base-level native tiled PICA200 surface. */
typedef struct {
    const char *bundle_sha256;
    const CupPicaArchiveRow *rows;
    uint32_t count;
} CupStartFxPicaCatalog;
extern const CupStartFxPicaCatalog cup_original_screen_fx_pica;
#endif
