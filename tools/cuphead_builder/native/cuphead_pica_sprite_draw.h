#ifndef CUPHEAD_PICA_SPRITE_DRAW_H
#define CUPHEAD_PICA_SPRITE_DRAW_H

#include "cuphead_pica_tex_citro3d.h"
#include "cuphead_pica_page_residency.h"
#include "cuphead_unity_sprite_links.h"

#define CUP_PICA_SPRITE_MAX 768u

typedef struct { float clip[4], uv[2], color[4]; } CupPicaSpriteVertex;
typedef struct {
    const CupBoundSpriteLinks *links;
    const unsigned char *renderer, *sprite, *material;
    uint32_t material_ordinal;
    uint32_t order;
    const CupPicaSpriteVertex *vertices;
    const uint16_t *indices;
    size_t vertex_count, index_count;
} CupPicaSpriteDraw;

/* Only packet bounds, identity and PICA binary32-to-float24 range. */
bool cup_pica_sprite_check_draw(const CupPicaSpriteDraw *);

#if defined(__3DS__) || defined(CUPHEAD_PICA_SPRITE_HOST_TEST)
#ifdef CUPHEAD_PICA_SPRITE_HOST_TEST
#include <3ds/types.h>
#include <3ds/gpu/enums.h>
#include <3ds/gpu/shaderProgram.h>
#include <c3d/texture.h>
#else
#include <citro3d.h>
#endif

/* The producer verifies original triangle order, UV, projection and color;
 * authorize must additionally verify that those exact inputs, the authentic
 * typed sprite/material pair and the selected GPU texture slot belong together
 * in this frame. No atlas convention, sort order, alpha/TEV or shader
 * equivalence is inferred by this adapter. */
typedef struct {
    CupPicaTextureSlot *texture;
    shaderProgram_s *program; /* Vertex ABI v0=clip, v1=uv, v2=RGBA; no geometry shader. */
    uint32_t pending_state_words; /* Conservative bound for all deferred C3D state writes. */
} CupPicaSpritePipeline;

typedef struct {
    bool (*authorize)(void *ctx,const CupPicaSpriteDraw *draw,CupPicaSpritePipeline *out);
    /* Called after geometry, links and texture have passed admission. Set only
     * the independently verified material/sampler state; do not draw, reenter,
     * switch command buffers, bind texture units, retire resources, or mutate
     * input draw records. The adapter exclusively owns texture unit zero.
     * Keep the context and bound resources live until the submitted frame retires. */
    void (*configure)(void *ctx,const CupPicaSpriteDraw *draw,C3D_Tex *tex);
} CupPicaSpriteDrawOps;

typedef struct CupPicaSpriteFrame {
    const struct CupPicaSpriteFrame *owner;
    CupPicaSpriteDrawOps ops;
    void *context;
    uint32_t next_order;
    const C3D_Tex *unit0_bound;
    bool submitting;
} CupPicaSpriteFrame;

/* Zero-init and keep this address stable; single render thread, C3D frame
 * must already be active. No state or texture sorting is done here. */
bool cup_pica_sprite_begin(CupPicaSpriteFrame *,const CupPicaSpriteDrawOps *,void *,uint32_t);
bool cup_pica_sprite_submit(CupPicaSpriteFrame *,const CupPicaSpriteDraw *);
/* Require that the material-authorized SDK pipeline actually selects the
 * same resident texture as the verified current-frame page packet. */
bool cup_pica_sprite_submit_on_page(CupPicaSpriteFrame *,const CupPicaSpriteDraw *,
                                    CupPicaPageCache *,const CupPicaPageTicket *);
/* Clears the adapter's sole CPU texture binding, never a GPU fence. */
bool cup_pica_sprite_end(CupPicaSpriteFrame *);
#endif
#endif
