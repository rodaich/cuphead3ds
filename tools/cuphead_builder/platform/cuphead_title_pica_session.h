#ifndef CUPHEAD_TITLE_PICA_SESSION_H
#define CUPHEAD_TITLE_PICA_SESSION_H
#include "cuphead_title_scene_request.h"
#include "cuphead_stage_sprite_pages.h"
#include "cuphead_pica_page_archive.h"
#include "cuphead_pica_sprite_draw.h"
#include "cuphead_title_page_catalog.h"
#include "cuphead_sprite_projection.h"


typedef struct CupTitlePicaSession {
    const struct CupTitlePicaSession *owner;
    const CupTitleSceneRequest *title;
    CupPicaArchive archive;
    CupPicaPageCache cache;
    uint32_t generation,route_count,frame_revision;
    const CupStageSpritePageRoute *routes;
    const CupTitlePageCatalog *catalog;
    bool drawing;
} CupTitlePicaSession;

/* The projected page number and all draw state remain caller-owned. This
 * session only supplies verified live renderer pages, never a substitute
 * preview or preloaded copy of the complete original texture archive. */
bool cup_title_pica_open(CupTitlePicaSession *,const CupTitleSceneRequest *,
    const CupPicaArchiveRow *,uint32_t,const CupStageSpritePageRoute *,uint32_t,
    const char *,void *,size_t,size_t,bool (*)(void *,uint32_t,uint64_t),void *,
    const CupPicaTextureOps *,void *);
/* Open the exact title catalog emitted beside the private PICA archive. */
bool cup_title_pica_open_catalog(CupTitlePicaSession *,const CupTitleSceneRequest *,
    const CupTitlePageCatalog *,const char *path,void *,size_t,size_t,
    bool (*)(void *,uint32_t,uint64_t),void *,const CupPicaTextureOps *,void *);
bool cup_title_pica_begin(CupTitlePicaSession *,uint64_t);
bool cup_title_pica_get(CupTitlePicaSession *,const CupBoundSpriteLinks *,
    const unsigned char *,const unsigned char *,uint32_t plane,uint32_t page,CupPicaPageTicket *);
/* Borrow authored scanline geometry only for a live, pinned page ticket. */
const CupPicaPageGeometryRow *cup_title_pica_geometry(CupTitlePicaSession *,const CupPicaPageTicket *);
void *cup_title_pica_borrow(CupTitlePicaSession *,const CupPicaPageTicket *);
/* Frame revision is captured at begin; a membership edit requires a
 * fresh frame. Frame authority must independently approve the exact projected UV/geometry,
 * material, blend/sampler and Unity draw order. Synchronous, read-only and
 * nonreentrant. This single-plane path never substitutes authored split alpha. */
typedef bool (*CupTitlePicaDrawAuthority)(void *,uint32_t,uint32_t,uint64_t,
    const CupStageSpritePageRoute *,uint32_t,const CupPicaSpriteDraw *);
bool cup_title_pica_prepare_draw(CupTitlePicaSession *,const unsigned char *transform,
    uint32_t page,const CupPicaSpriteDraw *,CupTitlePicaDrawAuthority,void *,CupPicaPageTicket *);
/* SDK title owner supplies the witnessed matrices, mesh/UVs and current
 * draw order. Packet memory is scratch until submit returns. No camera or
 * Unity material/sort defaults are installed. */
#ifdef __3DS__
bool cup_title_pica_submit_projected(CupTitlePicaSession *,const CupSpriteOrthoProjection *,
    uint32_t width,uint32_t height,const CupOpeningPageMeshRow *,const CupBoundSpriteLinks *,
    uint32_t draw_order,CupPicaSpriteVertex *,uint32_t vertex_capacity,
    CupTitlePicaDrawAuthority,void *,CupPicaSpriteFrame *);
bool cup_title_pica_submit_draw(CupTitlePicaSession *,const unsigned char *transform,
    uint32_t page,const CupPicaSpriteDraw *,CupTitlePicaDrawAuthority,void *,CupPicaSpriteFrame *);
#endif
bool cup_title_pica_seal(CupTitlePicaSession *);
bool cup_title_pica_ack(CupTitlePicaSession *,uint64_t);
bool cup_title_pica_close(CupTitlePicaSession *);
#endif
