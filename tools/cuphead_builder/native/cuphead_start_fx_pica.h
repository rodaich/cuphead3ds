#ifndef CUPHEAD_START_FX_PICA_H
#define CUPHEAD_START_FX_PICA_H
#include "cuphead_pica_page_catalog.h"
#include "cuphead_start_fx_payload.h"
#define CUP_START_FX_PAGE_NAMESPACE UINT32_C(0x46584331)

/* Builder-proven, private data ordered by exact original Texture2D ordinal.
   Every row is a complete base-level native tiled PICA200 surface. */
typedef struct {
    const char *bundle_sha256;
    const CupPicaArchiveRow *rows;
    uint32_t count;
} CupStartFxPicaCatalog;
extern const CupStartFxPicaCatalog cup_original_screen_fx_pica;
typedef struct CupStartFxPicaBinding {
    const struct CupStartFxPicaBinding *owner;
    const CupStartFxPayload *payload;
    const CupStartFxPicaCatalog *catalog;
    uint32_t generation;
} CupStartFxPicaBinding;

/* No GPU operation here. A page key belongs to the exact original wrapper
 * and may then be acquired from the renderer's authenticated page archive. */
int cup_start_fx_pica_bind(CupStartFxPicaBinding *,uint32_t,const CupStartFxPayload *,
                          const CupStartFxPicaCatalog *);
int cup_start_fx_pica_page_key(const CupStartFxPicaBinding *,const unsigned char *,CupPicaPageKey *);
#endif
