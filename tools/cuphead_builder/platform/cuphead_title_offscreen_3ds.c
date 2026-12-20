#include "cuphead_title_offscreen_3ds.h"
#include "cuphead_object_arena.h"
#include <3ds/allocator/linear.h>
#include <3ds/result.h>
#include <stdlib.h>
#include <3ds/services/gspgpu.h>
#include "cuphead_opening_scanout.h"
#include "cuphead_scene_membership.h"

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

static bool texture_edge(uint32_t n)
{
    return n>=8u && n<=1024u && !(n&(n-1u));
}

bool cup_title_display_3ds_mount(CupTitleDisplay3ds *d,const CupTitleSceneRequest *title,
    const CupTitlePageCatalog *catalog,const char *path,size_t scratch_limit,size_t resident_limit,
    const CupPicaTextureOps *ops,void *texture_context)
{
    if (!d || d->transitioning || d->queue.owner || d->pages.owner || d->scratch || d->scratch_bytes ||
        !title || title->generation<=d->pages.cache.newest_generation ||
        title->generation!=cup_rt_generation() ||
        !cup_title_scene_request_is_active(title) || !catalog || catalog->build_index!=1u ||
        !catalog->pages || !catalog->page_count || catalog->page_count>4096u ||
        !catalog->geometry || !catalog->routes || !catalog->route_count || catalog->route_count>256u ||
        !ops || !ops->permit || !ops->create || !ops->upload || !ops->destroy) return false;
    size_t largest=0;
    for (uint32_t i=0;i<catalog->page_count;++i) {
        const CupPicaArchiveRow *page=catalog->pages+i;
        if (!texture_edge(page->width) || !texture_edge(page->height) ||
            page->bytes!=(uint32_t)page->width*page->height*4u ||
            page->bytes>scratch_limit || page->bytes>resident_limit) return false;
        if (page->bytes>largest) largest=page->bytes;
    }
    d->transitioning=true;
    void *scratch=malloc(largest);
    const bool ok=scratch && cup_title_offscreen_3ds_open(&d->queue,&d->pages) &&
        cup_title_pica_open_catalog(&d->pages,title,catalog,path,scratch,largest,resident_limit,
                                   cup_title_offscreen_3ds_device_done,&d->queue,ops,texture_context);
    if (ok) {
        d->scratch=scratch;
        d->scratch_bytes=largest;
    } else {
        if (d->queue.owner==&d->queue) (void)cup_title_offscreen_3ds_close(&d->queue);
        free(scratch);
    }
    d->transitioning=false;
    return ok;
}

bool cup_title_display_3ds_unmount(CupTitleDisplay3ds *d)
{
    if (!d || d->transitioning) return false;
    if (!d->scratch) return !d->queue.owner && !d->pages.owner && !d->scratch_bytes;
    if (!owned(&d->queue) || d->queue.pages!=&d->pages || d->queue.busy ||
        d->queue.generation!=cup_rt_generation()) return false;
    d->transitioning=true;
    /* If close reports a file error after releasing the page owner, keep the
     * queue and scratch for a clean second call. Do not reuse the old image. */
    const bool ok=(!d->queue.pending || cup_title_offscreen_3ds_drain(&d->queue)) &&
        (!d->pages.owner || cup_title_pica_close(&d->pages)) &&
        cup_title_offscreen_3ds_close(&d->queue);
    if (ok) {
        free(d->scratch);
        d->scratch=NULL;
        d->scratch_bytes=0;
    }
    d->transitioning=false;
    return ok;
}

static bool current(const CupTitleOffscreen3ds *s,const CupOriginalDeviceBoot *boot,
    uint32_t g,uint32_t epoch,uint32_t frame,uint32_t revision,
    const unsigned char *renderer,const CupBoundSpriteLinks *links)
{
    return owned(s) && s->generation==g && g==cup_rt_generation() &&
        s->last_frame==frame && s->completed==frame && !s->pending &&
        s->pages->owner==s->pages && s->pages->title==&boot->session.title &&
        s->pages->cache.done==frame && s->pages->frame_revision==revision &&
        revision==cup_u_scene_membership_world_revision(g) &&
        cup_original_device_boot_title_sprite(boot,g,epoch,frame,renderer)==links;
}

bool cup_title_offscreen_3ds_present(CupTitleOffscreen3ds *s,CupOriginalDeviceBoot *boot,
    uint32_t g,uint32_t epoch,uint32_t frame,CupTitleOffscreenSetup setup,void *setup_context,
    CupPicaSpriteFrame *gpu,const CupPicaSpriteDrawOps *pipeline,void *pipeline_context,uint32_t first_order,
    const CupDeviceTitleSpriteDraw *items,uint32_t count,CupPicaSpriteVertex *vertices,uint32_t capacity,
    CupTitlePicaDrawAuthority authority,void *authority_context)
{
    if (!owned(s) || s->busy || g!=s->generation || !boot || !items || !count || !items[0].view ||
        gfxGetScreenFormat(GFX_TOP)!=GSP_BGR8_OES || gfxIsWide() || gfxIs3D()) return false;
    const unsigned char *renderer=items[0].view->renderer;
    const CupBoundSpriteLinks *links=cup_original_device_boot_title_sprite(boot,g,epoch,frame,renderer);
    const uint32_t revision=cup_u_scene_membership_world_revision(g);
    const uint8_t *raw=NULL;
    if (!links || !revision || !cup_title_offscreen_3ds_render(s,boot,g,epoch,frame,setup,setup_context,
            gpu,pipeline,pipeline_context,first_order,items,count,vertices,capacity,authority,
            authority_context,&raw)) return false;
    s->busy=true;
    bool ok=false;
    u16 w=0,h=0;
    if (raw==(const uint8_t *)s->linear && current(s,boot,g,epoch,frame,revision,renderer,links) &&
        gfxGetScreenFormat(GFX_TOP)==GSP_BGR8_OES && !gfxIsWide() && !gfxIs3D()) {
        uint8_t *fb=gfxGetFramebuffer(GFX_TOP,GFX_LEFT,&w,&h);
        const uintptr_t a=(uintptr_t)raw,b=(uintptr_t)fb;
        if (fb && w==CUP_OPENING_SCANOUT_H && h==CUP_OPENING_SCANOUT_W &&
            CUP_OPENING_RT_BYTES<=UINTPTR_MAX-a && CUP_OPENING_SCANOUT_BYTES<=UINTPTR_MAX-b &&
            (a+CUP_OPENING_RT_BYTES<=b || b+CUP_OPENING_SCANOUT_BYTES<=a)) {
            /* GX linear and libctru top-screen memory use the same 240x400
             * rotated order. Drop only A: A,B,G,R -> B,G,R. */
            for (size_t i=0;i<CUP_OPENING_SCANOUT_W*CUP_OPENING_SCANOUT_H;++i) {
                fb[3*i]=raw[4*i+1];
                fb[3*i+1]=raw[4*i+2];
                fb[3*i+2]=raw[4*i+3];
            }
            if (R_SUCCEEDED(GSPGPU_FlushDataCache(fb,CUP_OPENING_SCANOUT_BYTES)) &&
                current(s,boot,g,epoch,frame,revision,renderer,links)) {
                gfxScreenSwapBuffers(GFX_TOP,false);
                ok=true;
            }
        }
    }
    s->busy=false;
    return ok;
}
