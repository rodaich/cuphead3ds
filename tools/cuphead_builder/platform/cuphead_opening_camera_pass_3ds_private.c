#include "cuphead_opening_camera_pass_3ds.h"
#include "cuphead_opening_draw_3ds.h"
#include "cuphead_opening_targets_3ds.h"
#include "cuphead_object_arena.h"

static int disjoint(const void *a,size_t na,const void *b,size_t nb)
{
    const uintptr_t ia=(uintptr_t)a,ib=(uintptr_t)b;
    return a && b && na && nb && na<=UINTPTR_MAX-ia && nb<=UINTPTR_MAX-ib &&
        (ia+na<=ib || ib+nb<=ia);
}

static int plain(void *ctx,const CupOpeningSceneTargets *t)
{
    CupOpeningCameraPass3ds *s=ctx;
    CupOpeningRasterSurface dst={0};
    if (!s || s->owner!=s || !s->attest_plain || s->cpu->busy || s->cpu->current ||
        s->scanout->staged.frame || t!=&s->scanout->scene->targets ||
        !cup_opening_camera_pass_3ds_current(s,t)) return 0;
    const CupOpeningRasterSurface src=s->source;
    uint32_t proof=0;
    s->busy=1;
    const int attested=s->attest_plain(s->ops.source_context,t,&proof);
    s->busy=0;
    if (attested!=1 || proof!=CUP_OPENING_PLAIN_PROOF || s->cpu->busy || s->cpu->current ||
        !cup_opening_camera_pass_3ds_current(s,t) || s->scanout->staged.frame ||
        s->cpu->admit_output!=cup_opening_targets_3ds_output ||
        !cup_opening_targets_3ds_plain_destination(s->cpu->output_context,t,&dst) ||
        !cup_opening_copy_identity_rgba(&src,&dst,proof) ||
        !cup_opening_camera_pass_3ds_current(s,t)) return 0;
    return cup_opening_scanout_3ds_stage_plain(s->scanout,t,&dst);
}

static int source_extent(void *ctx,const CupOpeningSceneTargets *t,uint32_t *width,uint32_t *height)
{
    CupOpeningCameraPass3ds *s=ctx;
    if (!s || s->owner!=s || !t || !width || !height || width==height ||
        t!=&s->scanout->scene->targets || !cup_opening_camera_pass_3ds_current(s,t) ||
        !s->source.rgba || s->source.rgba!=s->source_mip.pixels ||
        s->source.width!=s->source_mip.width || s->source.height!=s->source_mip.height ||
        s->source.stride!=s->source_mip.stride || s->source.bytes!=s->source_mip.bytes ||
        s->source.width!=CUP_OPENING_SCANOUT_W || s->source.height!=CUP_OPENING_SCANOUT_H ||
        s->source.stride!=s->source.width*4u || s->source.bytes!=s->source.stride*s->source.height)
        return 0;
    *width=s->source.width;*height=s->source.height;
    return 1;
}

/* Keep the checked entry visible to the final startup link audit. */
__attribute__((noinline))
int cup_original_opening_camera_pass_3ds_bind(CupOpeningCameraPass3ds *pass,
    CupOpeningScanout3ds *scanout,CupOpeningDraw3ds *draw,CupOpeningTargetLease *lease,
    CupOpeningDescribeCameraSource describe,CupOpeningAttestPlain attest,CupOpeningResolveTargets resolve,
    void *source_context,uint8_t *rows,size_t bytes,
    const CupStartFxRender *unity,CupOpeningSubmitCpu *cpu,CupOpeningFxViews *fx,
    CupOpeningSceneFrameServices *out)
{
    if (!pass || pass->owner || !describe || !attest || !resolve || !source_context || !unity || !unity->settings_filter || !scanout ||
        scanout->owner!=scanout || !draw || draw->owner!=draw || draw->busy ||
        !cup_opening_draw_3ds_has_source(draw) || !draw->offscreen || !draw->boot || scanout->scene!=&draw->boot->opening_frame ||
        scanout->scene->owner || draw->boot->attempted || !lease || lease->owner!=lease ||
        lease->read!=cup_opening_targets_3ds_read || lease->busy || lease->held.frame || !lease->generation ||
        lease->generation!=cup_rt_generation() || !out || !cpu || cpu->view || !cpu->active ||
        cpu->admit_output || cpu->output_context ||
        !cpu->capture || !cpu->builtin || !cpu->material_texture || !fx ||
        !disjoint(fx->encoded,fx->encoded_capacity,fx->rgba,fx->rgba_capacity) ||
        !disjoint(fx->encoded,fx->encoded_capacity,rows,bytes) ||
        !disjoint(fx->rgba,fx->rgba_capacity,rows,bytes) ||
        !disjoint(fx->encoded,fx->encoded_capacity,scanout->bgr,CUP_OPENING_SCANOUT_BYTES) ||
        !disjoint(fx->rgba,fx->rgba_capacity,scanout->bgr,CUP_OPENING_SCANOUT_BYTES)) return 0;

#ifdef __3DS__
    /* Setup is earlier than Start; the private provider must wire the
       deferred, file-backed bank, not an already-open fixture payload. */
    if (fx->payload || !fx->borrow_payload || !fx->payload_context) return 0;
#endif
    CupOpeningTargets3ds *registry=lease->context;
    if (!registry || registry->owner!=registry || registry->lease!=lease ||
        registry->boot!=draw->boot || registry->offscreen!=draw->offscreen ||
        registry->scanout!=scanout || registry->generation!=lease->generation ||
        !registry->surfaces || registry->resolve || registry->resolve_context || registry->resolving ||
        registry->fx_views || registry->fx_encoded || registry->fx_rgba ||
        registry->fx_encoded_bytes || registry->fx_rgba_bytes)
        return 0;
    const CupOpeningSurfaces3ds *mounted=registry->surfaces;
    const CupOpeningOffscreen3ds *offscreen=draw->offscreen;
    const C3D_RenderTarget *target=offscreen->target;
    if (mounted->owner!=mounted || mounted->busy || mounted->registry!=registry ||
        mounted->generation!=lease->generation || &mounted->offscreen!=offscreen ||
        &mounted->scanout!=scanout || registry->source_rows!=rows || mounted->rows!=rows ||
        mounted->scratch!=rows || mounted->rows_bytes!=bytes || bytes!=CUP_OPENING_RT_BYTES ||
        !target || target->linked || target->frameBuf.width!=CUP_OPENING_RT_WIDTH ||
        target->frameBuf.height!=CUP_OPENING_RT_HEIGHT || target->frameBuf.colorFmt!=GPU_RB_RGBA8 ||
        target->frameBuf.depthFmt!=GPU_RB_DEPTH24_STENCIL8 || !offscreen->linear ||
        ((uintptr_t)offscreen->linear&127u))
        return 0;
    const void *gpu[]={target->frameBuf.colorBuf,target->frameBuf.depthBuf,offscreen->linear};
    for (unsigned i=0;i<sizeof gpu/sizeof gpu[0];++i) {
        if (!disjoint(rows,bytes,gpu[i],bytes) ||
            !disjoint(scanout->bgr,CUP_OPENING_SCANOUT_BYTES,gpu[i],bytes) ||
            !disjoint(fx->encoded,fx->encoded_capacity,gpu[i],bytes) ||
            !disjoint(fx->rgba,fx->rgba_capacity,gpu[i],bytes))
            return 0;
        for (unsigned j=0;j<i;++j)
            if (!disjoint(gpu[i],bytes,gpu[j],bytes)) return 0;
    }
    const CupOpeningCameraPass3ds prior_pass=*pass;
    const CupOpeningSubmitCpu prior_cpu=*cpu;
    CupOpeningSceneFrameServices staged={0};
    const CupOpeningCameraPassOps ops={
        .context=draw,.reserve=cup_opening_targets_3ds_reserve,.matches=cup_opening_target_lease_matches,
        .release=cup_opening_target_lease_release,.draw=cup_opening_draw_3ds_render,.target_context=lease,
        .describe_source=describe,.source_context=source_context,.settle=cup_opening_draw_3ds_settle
    };
    if (!cup_opening_camera_pass_3ds_bind(pass,draw->offscreen,scanout,&ops,rows,bytes,unity,cpu,&staged))
        return 0;
    if (!cup_original_opening_attach_material_mips(fx,cpu)) {
        *pass=prior_pass;
        *cpu=prior_cpu;
        return 0;
    }
    registry->fx_views=fx;
    registry->fx_encoded=fx->encoded;
    registry->fx_rgba=fx->rgba;
    registry->fx_encoded_bytes=fx->encoded_capacity;
    registry->fx_rgba_bytes=fx->rgba_capacity;
    registry->resolve=resolve;
    registry->resolve_context=source_context;
    cpu->admit_output=cup_opening_targets_3ds_output;
    cpu->output_context=registry;
    pass->attest_plain=attest;
    staged.plain=plain;
    staged.source_extent=source_extent;
    staged.use_boot_settings=1;
    *out=staged;
    return 1;
}


int cup_original_opening_camera_pass_3ds_mount(CupOpeningCameraPass3ds *pass,
    CupOpeningDraw3ds *draw,CupOpeningSurfaces3ds *surfaces,CupOpeningTargets3ds *registry,
    CupOpeningTargetLease *lease,CupOpeningDescribeCameraSource describe,CupOpeningAttestPlain attest,
    CupOpeningResolveTargets resolve,void *context,const CupStartFxRender *unity,
    CupOpeningSubmitCpu *cpu,CupOpeningFxViews *fx,CupOpeningSceneFrameServices *out)
{
    if (!pass || pass->owner || !draw || draw->owner!=draw || !draw->boot ||
        draw->busy || !surfaces || draw->offscreen!=&surfaces->offscreen ||
        draw->boot->owner || draw->boot->session.busy || draw->boot->opening_drawing ||
        draw->boot->opening_frame.owner || draw->boot->opening_frame.busy ||
        surfaces->offscreen.busy || surfaces->scanout.busy || surfaces->scanout.staged.frame ||
        !registry || !lease || !out ||
        !cup_opening_targets_3ds_mount(registry,draw->boot,surfaces,lease))
        return 0;
    if (cup_original_opening_camera_pass_3ds_bind(pass,&surfaces->scanout,draw,lease,describe,attest,
            resolve,context,surfaces->rows,surfaces->rows_bytes,unity,cpu,fx,out))
        return 1;
    /* No callbacks or draw happened in bind. These same fresh mounted
       objects still satisfy the registry unmount preconditions. */
    (void)cup_opening_targets_3ds_unmount(registry);
    return 0;
}

#ifdef __3DS__
int cup_original_opening_draw_3ds_mount(CupOpeningDraw3ds *draw,CupOriginalDeviceBoot *boot,
    CupOpeningOffscreen3ds *target,CupOpeningPages3ds *bank,size_t max_scratch,size_t texture_budget,
    CupPicaSpriteVertex *vertices,uint32_t capacity,const CupOpeningDrawOps3ds *ops)
{
    const CupOpeningPageCatalog *catalog=&cup_original_boot_page_catalog;
    const CupOpeningPageMeshCatalog *meshes=&cup_original_boot_page_meshes;
    if (!draw || draw->owner || !boot || boot->attempted || !target || target->owner!=target ||
        !bank || bank->owner || !vertices || !capacity || capacity>CUP_PICA_SPRITE_MAX ||
        !ops || !ops->capture || !ops->authorize || !ops->pipeline.authorize || !ops->pipeline.configure ||
        catalog->build_index || meshes->count>256u || (!!meshes->count!=!!meshes->rows))
        return 0;
    const int has_pages=catalog->page_count!=0;
    if (has_pages) {
        if (!cup_opening_pages_3ds_open_measured(bank,target,CUP_OPENING_PAGE_ARCHIVE_SD,catalog,
                max_scratch,texture_budget,cup_pica_citro3d_ops(),&draw->texture_gate))
            return 0;
    } else if (catalog->route_count || catalog->pages || catalog->geometry || catalog->routes || meshes->count) {
        return 0;
    }
    draw->texture_gate=(CupPicaCitro3dGate){draw,cup_opening_draw_3ds_page_permit};
    if (cup_opening_draw_3ds_bind(draw,boot,target,&bank->cache,vertices,capacity,ops) &&
        cup_opening_draw_3ds_bind_source(draw,has_pages?bank:NULL,catalog,meshes))
        return 1;
    *draw=(CupOpeningDraw3ds){0};
    if (has_pages) (void)cup_opening_pages_3ds_close(bank);
    return 0;
}
#endif
