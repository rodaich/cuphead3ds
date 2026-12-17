#include "cuphead_pica_sprite_draw.h"

static bool f24_input(float x)
{
    /* Ordered comparison rejects NaN and the float24 infinity exponent. */
    return x > -0x1p64f && x < 0x1p64f;
}

bool cup_pica_sprite_check_draw(const CupPicaSpriteDraw *draw)
{
    if (!draw || !draw->renderer || !draw->sprite || !draw->material ||
        !draw->vertices || !draw->indices || !draw->vertex_count ||
        draw->vertex_count>CUP_PICA_SPRITE_MAX || !draw->index_count ||
        draw->index_count>CUP_PICA_SPRITE_MAX || draw->index_count%3)
        return false;
    const unsigned char *sprite=NULL,*material=NULL;
    uint32_t count=0;
    if (!cup_u_read_sprite_link(draw->links,draw->renderer,&sprite,&count)
        || sprite!=draw->sprite || draw->material_ordinal>=count
        || !cup_u_read_material_link(draw->links,draw->renderer,draw->material_ordinal,&material)
        || material!=draw->material)
        return false;
    for (size_t i=0;i<draw->index_count;++i) {
        uint16_t index=draw->indices[i];
        if (index>=draw->vertex_count)
            return false;
        const CupPicaSpriteVertex *v=&draw->vertices[index];
        for (unsigned c=0;c<4;++c)
            if (!f24_input(v->clip[c]) || !f24_input(v->color[c]))
                return false;
        if (!f24_input(v->uv[0]) || !f24_input(v->uv[1]))
            return false;
    }
    return true;
}

#if defined(__3DS__) || defined(CUPHEAD_PICA_SPRITE_RETIRE_HOST_TEST)

static bool valid_frame(const CupPicaSpriteFrame *frame)
{
    return frame && frame->owner==frame && !frame->submitting
        && frame->ops.authorize && frame->ops.configure;
}

bool cup_pica_sprite_begin(CupPicaSpriteFrame *frame,const CupPicaSpriteDrawOps *ops,
                          void *context,uint32_t first)
{
    if (!frame || frame->owner || frame->submitting || frame->unit0_bound || !ops || !ops->authorize
        || !ops->configure || first==UINT32_MAX)
        return false;
    frame->ops=*ops;
    frame->context=context;
    frame->next_order=first;
    frame->owner=frame;
    return true;
}

bool cup_pica_sprite_end(CupPicaSpriteFrame *frame)
{
    if (!valid_frame(frame))
        return false;
    /* Citro3D TexBind accepts NULL on unit zero (texture.c). Do not
     * pass NULL to units 1/2: those check the texture type first.
     * Already submitted GPU work still requires the offscreen fence. */
    if (frame->unit0_bound)
        C3D_TexBind(0,NULL);
    frame->unit0_bound=false;
    frame->owner=NULL;
    frame->context=NULL;
    frame->ops=(CupPicaSpriteDrawOps){0};
    frame->next_order=0;
    return true;
}

#endif

#ifdef __3DS__
static bool citro_texture(const CupPicaTextureSlot *slot)
{
    if (!slot)
        return false;
    const CupPicaTextureOps *ops=cup_pica_citro3d_ops();
    return slot->ops.permit==ops->permit && slot->ops.create==ops->create
        && slot->ops.upload==ops->upload && slot->ops.destroy==ops->destroy;
}

static bool available_words(uint32_t draw_words,uint32_t state_words)
{
    u32 *base=NULL,words=0,offset=0;
    GPUCMD_GetBuffer(&base,&words,&offset);
    if (!base || offset>words || draw_words>words-offset)
        return false;
    return state_words<=words-offset-draw_words;
}

static bool submit(CupPicaSpriteFrame *frame,const CupPicaSpriteDraw *draw,
                   CupPicaPageCache *cache,const CupPicaPageTicket *ticket)
{
    const CupPicaTextureSlot *expected=ticket ? cup_pica_pages_ticket_slot(cache,ticket) : NULL;
    if (ticket && !expected)
        return false;
    CupPicaSpritePipeline pipeline={0};
    if (!frame->ops.authorize(frame->context,draw,&pipeline) ||
        (expected && pipeline.texture!=expected) || !citro_texture(pipeline.texture) || !pipeline.program ||
        !pipeline.program->vertexShader || pipeline.program->geometryShader)
        return false;
    if (ticket && cup_pica_pages_ticket_slot(cache,ticket)!=expected)
        return false;
    C3D_Tex *tex=cup_pica_texture_borrow(pipeline.texture);
    if (!tex || !tex->data || tex->fmt!=GPU_RGBA8 || tex->maxLevel || tex->minLevel
        || C3D_TexGetType(tex)!=GPU_TEX_2D)
        return false;
    /* libctru IncrementalWrites on 3 words writes 4 words/attribute.
     * Three attributes per vertex; reserve 32 additional direct words:
     * Citro3D immediate begin/end take 18 and finalization <=4.
     * The permission layer accounts separately for deferred context writes. */
    const uint32_t need=(uint32_t)draw->index_count*12u+32u;
    if (!available_words(need,pipeline.pending_state_words))
        return false;

    C3D_AttrInfo attrs;
    AttrInfo_Init(&attrs);
    if (AttrInfo_AddLoader(&attrs,0,GPU_FLOAT,4)!=0 ||
        AttrInfo_AddLoader(&attrs,1,GPU_FLOAT,2)!=1 ||
        AttrInfo_AddLoader(&attrs,2,GPU_FLOAT,4)!=2)
        return false;
    frame->ops.configure(frame->context,draw,tex);
    if (!available_words(need,pipeline.pending_state_words) ||
        (ticket && cup_pica_pages_ticket_slot(cache,ticket)!=expected))
        return false;
    C3D_BindProgram(pipeline.program);
    C3D_SetAttrInfo(&attrs);
    C3D_TexBind(0,tex);
    frame->unit0_bound=true;
    C3D_ImmDrawBegin(GPU_TRIANGLES);
    for (size_t i=0;i<draw->index_count;++i) {
        const CupPicaSpriteVertex *v=&draw->vertices[draw->indices[i]];
        C3D_ImmSendAttrib(v->clip[0],v->clip[1],v->clip[2],v->clip[3]);
        C3D_ImmSendAttrib(v->uv[0],v->uv[1],0.0f,1.0f);
        C3D_ImmSendAttrib(v->color[0],v->color[1],v->color[2],v->color[3]);
    }
    C3D_ImmDrawEnd();
    return true;
}

static bool submit_frame(CupPicaSpriteFrame *frame,const CupPicaSpriteDraw *draw,
                         CupPicaPageCache *cache,const CupPicaPageTicket *ticket)
{
    if (!valid_frame(frame) || !draw || draw->order!=frame->next_order ||
        draw->order==UINT32_MAX || !cup_pica_sprite_check_draw(draw))
        return false;
    frame->submitting=true;
    const bool drawn=submit(frame,draw,cache,ticket);
    frame->submitting=false;
    if (drawn)
        ++frame->next_order;
    return drawn;
}
bool cup_pica_sprite_submit(CupPicaSpriteFrame *frame,const CupPicaSpriteDraw *draw)
{
    return submit_frame(frame,draw,NULL,NULL);
}

bool cup_pica_sprite_submit_on_page(CupPicaSpriteFrame *frame,const CupPicaSpriteDraw *draw,
                                    CupPicaPageCache *cache,const CupPicaPageTicket *ticket)
{
    return cache && ticket && submit_frame(frame,draw,cache,ticket);
}
#endif
