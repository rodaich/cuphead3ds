#include "cuphead_title_offscreen_3ds.h"
#include "cuphead_object_arena.h"
#include <3ds/allocator/linear.h>

static bool owned(const CupTitleOffscreen3ds *s)
{ return s && s->owner==s && s->pages && s->target && s->linear && s->generation; }

bool cup_title_offscreen_3ds_open(CupTitleOffscreen3ds *s,CupTitlePicaSession *pages)
{
    const uint32_t g=cup_rt_generation();
    if (!s || s->owner || s->busy || s->generation || !pages || pages->owner || !g)
        return false;
    u32 *linear=linearMemAlign(CUP_OPENING_RT_BYTES,128);
    if (!linear) return false;
    C3D_RenderTarget *target=C3D_RenderTargetCreate(CUP_OPENING_RT_WIDTH,CUP_OPENING_RT_HEIGHT,
                                                    GPU_RB_RGBA8,GPU_RB_DEPTH24_STENCIL8);
    if (!target) { linearFree(linear); return false; }
    *s=(CupTitleOffscreen3ds){.owner=s,.pages=pages,.target=target,.linear=linear,.generation=g};
    return true;
}

bool cup_title_offscreen_3ds_close(CupTitleOffscreen3ds *s)
{
    if (!owned(s) || s->busy || s->pending || s->pages->owner) return false;
    C3D_RenderTargetDelete(s->target);
    linearFree(s->linear);
    *s=(CupTitleOffscreen3ds){0};
    return true;
}

bool cup_title_offscreen_3ds_device_done(void *context,uint32_t g,uint64_t frame)
{
    const CupTitleOffscreen3ds *s=context;
    return owned(s) && g==s->generation && frame && frame==s->completed;
}

static bool drain(CupTitleOffscreen3ds *s)
{
    if (!s->pending) return true;
    if (!cup_opening_offscreen_3ds_readback(s->target,s->linear)) return false;
    s->completed=s->pending;
    CupTitlePicaSession *pages=s->pages;
    if (pages->cache.issued==s->pending && pages->cache.done<s->pending &&
        !cup_title_pica_ack(pages,s->pending)) return false;
    s->pending=0;
    return true;
}

bool cup_title_offscreen_3ds_drain(CupTitleOffscreen3ds *s)
{
    if (!owned(s) || s->busy || !s->pending) return false;
    s->busy=true;
    const bool ok=drain(s);
    s->busy=false;
    return ok;
}

bool cup_title_offscreen_3ds_render(CupTitleOffscreen3ds *s,CupOriginalDeviceBoot *boot,
    uint32_t g,uint32_t epoch,uint32_t frame,CupTitleOffscreenSetup setup,void *setup_context,
    CupPicaSpriteFrame *gpu,const CupPicaSpriteDrawOps *pipeline,void *pipeline_context,uint32_t first_order,
    const CupDeviceTitleSpriteDraw *items,uint32_t count,CupPicaSpriteVertex *vertices,uint32_t capacity,
    CupTitlePicaDrawAuthority authority,void *authority_context,const uint8_t **raw)
{
    if (!owned(s) || s->busy || s->pending || g!=s->generation || g!=cup_rt_generation() ||
        !frame || frame<=s->last_frame || !boot || !setup || !raw || !gpu || !pipeline || !authority ||
        !items || !count || !items[0].view || !vertices || !capacity ||
        !cup_original_device_boot_title_sprite(boot,g,epoch,frame,items[0].view->renderer)) return false;
    CupTitlePicaSession *pages=s->pages;
    if (pages->owner!=pages || pages->title!=&boot->session.title || pages->generation!=g ||
        pages->drawing || pages->cache.open || pages->cache.done!=pages->cache.sealed ||
        pages->archive.device_context!=s || pages->archive.device_done!=cup_title_offscreen_3ds_device_done)
        return false;
    s->busy=true;
    if (!C3D_FrameBegin(0)) { s->busy=false; return false; }
    s->last_frame=frame;
    const bool bound=C3D_FrameDrawOn(s->target);
    if (bound) s->pending=frame;
    const bool drawn=bound && setup(setup_context,g,epoch,frame) &&
        cup_original_device_boot_draw_title_sprites(boot,g,epoch,frame,pages,gpu,pipeline,pipeline_context,
            first_order,CUP_OPENING_RT_HEIGHT,CUP_OPENING_RT_WIDTH,items,count,vertices,capacity,
            authority,authority_context);
    C3D_FrameEnd(0);
    /* Drain even if the batch refused after issuing commands. Never ack on
     * FrameEnd alone: only the synchronous readback proves completion. */
    const bool retired=drain(s);
    const bool ok=drawn && retired && s->completed==frame &&
        cup_original_device_boot_title_sprite(boot,g,epoch,frame,items[0].view->renderer);
    s->busy=false;
    if (ok) *raw=(const uint8_t *)s->linear;
    return ok;
}
