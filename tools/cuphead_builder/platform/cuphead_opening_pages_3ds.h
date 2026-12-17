#ifndef CUPHEAD_OPENING_PAGES_3DS_H
#define CUPHEAD_OPENING_PAGES_3DS_H
#include "cuphead_opening_offscreen_3ds.h"
#include "cuphead_pica_page_archive.h"
#include "cuphead_opening_page_catalog.h"

/* Same private SD layout written by startup-link. */
#define CUP_OPENING_PAGE_ARCHIVE_SD "sdmc:/3ds/cuphead3ds/boot-pages.bin"

typedef struct CupOpeningPages3ds {
    const struct CupOpeningPages3ds *owner;
    const CupOpeningOffscreen3ds *offscreen;
    const CupOpeningPageCatalog *catalog;
    CupPicaArchive archive;
    CupPicaPageCache cache;
    void *owned_scratch;
    uint32_t generation;
} CupOpeningPages3ds;

/* Mount the private scene-0 boot-pages.bin with its independently generated
 * catalog. The render owner borrows this cache only for this offscreen pass;
 * never share it with scanout or scene 1. The caller owns archive scratch and
 * the actual texture backend through close. Empty camera passes need no bank. */
bool cup_opening_pages_3ds_open(CupOpeningPages3ds *,CupOpeningOffscreen3ds *,const char *,
    const CupPicaArchiveRow *,uint32_t,void *,size_t,size_t,const CupPicaTextureOps *,void *);
/* Typed startup mount from the scene-0 builder manifest. Empty means no
 * archive to open, not successful camera initialization. */
bool cup_opening_pages_3ds_open_catalog(CupOpeningPages3ds *,CupOpeningOffscreen3ds *,const char *,
    const CupOpeningPageCatalog *,void *,size_t,size_t,const CupPicaTextureOps *,void *);
/* Startup variant, allocating only the largest independently verified
 * single page. Max scratch and live texture budget are separate caps. */
bool cup_opening_pages_3ds_open_measured(CupOpeningPages3ds *,CupOpeningOffscreen3ds *,const char *,
    const CupOpeningPageCatalog *,size_t,size_t,const CupPicaTextureOps *,void *);
CupPicaPageCache *cup_opening_pages_3ds_cache(CupOpeningPages3ds *,const CupOpeningOffscreen3ds *);
/* Close after the compositor settles its last pass and unbinds textures.
 * Refusal keeps the file and any remaining texture debt owned for retry. */
bool cup_opening_pages_3ds_close(CupOpeningPages3ds *);
#endif
