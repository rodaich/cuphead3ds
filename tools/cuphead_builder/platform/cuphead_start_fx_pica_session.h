#ifndef CUPHEAD_START_FX_PICA_SESSION_H
#define CUPHEAD_START_FX_PICA_SESSION_H
#include "cuphead_start_fx_pica.h"
#include "cuphead_pica_page_archive.h"
#include "cuphead_pica_tex_citro3d.h"

typedef struct CupStartFxPicaSession {
    const struct CupStartFxPicaSession *owner;
    CupStartFxPicaBinding wrappers;
    CupPicaArchive archive;
    CupPicaPageCache cache;
    uint32_t generation;
} CupStartFxPicaSession;

/* Caller owns native engine render thread, scratch page, storage and
 * confirmed GPU equivalence. This only supplies the original texture.
 * Shader program, sampler state, UVs, actual draw and presentation are
 * not inferred. Frame fences must come from the initialized device. */
bool cup_start_fx_pica_session_open(CupStartFxPicaSession *,uint32_t,const CupStartFxPayload *,
    const CupStartFxPicaCatalog *,const char *,void *,size_t,size_t,
    bool (*done)(void *,uint32_t,uint64_t),void *,const CupPicaTextureOps *,void *);
#ifdef __3DS__
bool cup_start_fx_pica_session_open_citro3d(CupStartFxPicaSession *,uint32_t,const CupStartFxPayload *,
    const CupStartFxPicaCatalog *,const char *,void *,size_t,size_t,
    bool (*done)(void *,uint32_t,uint64_t),void *,CupPicaCitro3dGate *);
#endif
bool cup_start_fx_pica_session_begin(CupStartFxPicaSession *,uint64_t);
bool cup_start_fx_pica_session_seal(CupStartFxPicaSession *);
bool cup_start_fx_pica_session_ack(CupStartFxPicaSession *,uint64_t);
bool cup_start_fx_pica_session_select(CupStartFxPicaSession *,const unsigned char *,CupPicaPageTicket *);
void *cup_start_fx_pica_session_borrow(CupStartFxPicaSession *,const CupPicaPageTicket *);
bool cup_start_fx_pica_session_close(CupStartFxPicaSession *);
#endif
