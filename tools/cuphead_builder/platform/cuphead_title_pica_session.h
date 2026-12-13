#ifndef CUPHEAD_TITLE_PICA_SESSION_H
#define CUPHEAD_TITLE_PICA_SESSION_H
#include "cuphead_title_scene_request.h"
#include "cuphead_stage_sprite_pages.h"
#include "cuphead_pica_page_archive.h"


typedef struct CupTitlePicaSession {
    const struct CupTitlePicaSession *owner;
    const CupTitleSceneRequest *title;
    CupPicaArchive archive;
    CupPicaPageCache cache;
    uint32_t generation,route_count;
    const CupStageSpritePageRoute *routes;
} CupTitlePicaSession;

/* The projected page number and all draw state remain caller-owned. This
 * session only supplies verified live renderer pages, never a substitute
 * preview or preloaded copy of the complete original texture archive. */
bool cup_title_pica_open(CupTitlePicaSession *,const CupTitleSceneRequest *,
    const CupPicaArchiveRow *,uint32_t,const CupStageSpritePageRoute *,uint32_t,
    const char *,void *,size_t,size_t,bool (*)(void *,uint32_t,uint64_t),void *,
    const CupPicaTextureOps *,void *);
bool cup_title_pica_begin(CupTitlePicaSession *,uint64_t);
bool cup_title_pica_get(CupTitlePicaSession *,const CupBoundSpriteLinks *,
    const unsigned char *,const unsigned char *,uint32_t plane,uint32_t page,CupPicaPageTicket *);
void *cup_title_pica_borrow(CupTitlePicaSession *,const CupPicaPageTicket *);
bool cup_title_pica_seal(CupTitlePicaSession *);
bool cup_title_pica_ack(CupTitlePicaSession *,uint64_t);
bool cup_title_pica_close(CupTitlePicaSession *);
#endif
