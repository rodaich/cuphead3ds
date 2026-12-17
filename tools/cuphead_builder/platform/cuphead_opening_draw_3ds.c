#include "cuphead_opening_draw_3ds.h"
#include "cuphead_object_arena.h"
#include "cuphead_scene_membership.h"

static int current(const CupOpeningDraw3ds *s,const CupOpeningCameraComponents *camera,
    uint32_t g,uint32_t epoch,uint32_t frame,uint32_t revision)
{
    CupOpeningCameraComponents observed;
    return s->boot->owner==s->boot && s->boot->opening_drawing && s->boot->session.busy &&
        s->boot->session.phase==CUP_ORIGINAL_BOOT_OPENING && s->boot->session.frame==frame &&
        g && g==s->boot->generation && g==cup_rt_generation() && epoch==s->boot->session.boot_epoch &&
        epoch==cup_u_scene_membership_world_epoch(g) && revision &&
        revision==cup_u_scene_membership_world_revision(g) &&
        s->offscreen->owner==s->offscreen && s->offscreen->busy && s->offscreen->generation==g &&
        s->offscreen->last_frame==frame && s->offscreen->target && !s->offscreen->target->linked &&
        s->offscreen->target->frameBuf.width==CUP_OPENING_RT_WIDTH &&
        s->offscreen->target->frameBuf.height==CUP_OPENING_RT_HEIGHT &&
        s->offscreen->target->frameBuf.colorFmt==GPU_RB_RGBA8 &&
        s->offscreen->target->frameBuf.depthFmt==GPU_RB_DEPTH24_STENCIL8 &&
        s->offscreen->target->frameBuf.colorBuf && s->offscreen->target->frameBuf.depthBuf &&
        s->offscreen->target->frameBuf.colorBuf!=s->offscreen->target->frameBuf.depthBuf &&
        cup_opening_camera_instance_read(s->offscreen->camera,s->offscreen->awake,s->offscreen->layout,&observed) &&
        observed.camera==camera->camera && observed.renderer_camera==camera->renderer_camera &&
        observed.effect==camera->effect;
}

int cup_opening_draw_3ds_bind(CupOpeningDraw3ds *s,CupOriginalDeviceBoot *boot,CupOpeningOffscreen3ds *target,
    CupPicaPageCache *pages,CupPicaSpriteVertex *scratch,uint32_t capacity,const CupOpeningDrawOps3ds *ops)
{
    if (!s || s->owner || !boot || !target || !pages || !scratch || !capacity ||
        capacity>CUP_PICA_SPRITE_MAX || !ops || !ops->capture || !ops->authorize ||
        !ops->pipeline.authorize || !ops->pipeline.configure) return 0;
    s->boot=boot;
    s->offscreen=target;
    s->pages=pages;
    s->scratch=scratch;
    s->scratch_capacity=capacity;
    s->ops=*ops;
    s->owner=s;
    return 1;
}

int cup_opening_draw_3ds_render(void *context,const CupOpeningCameraComponents *camera)
{
    CupOpeningDraw3ds *s=context;
    if (!s || s->owner!=s || s->busy || !camera || !camera->camera || !camera->effect ||
        !camera->renderer_camera) return 0;
    const uint32_t g=s->boot->generation,epoch=s->boot->session.boot_epoch,frame=s->boot->session.frame;
    const uint32_t revision=cup_u_scene_membership_world_revision(g);
    if (!frame || !current(s,camera,g,epoch,frame,revision)) return 0;
    s->busy=1;
    int ok=0;
    CupOpeningDrawPlan3ds plan={0};
    if (s->ops.capture(s->ops.context,camera,g,epoch,frame,revision,&plan)!=1 ||
        !current(s,camera,g,epoch,frame,revision)) goto done;
    if (plan.clear_only) {
        if (plan.clear_only!=CUP_OPENING_CLEAR_ONLY_VERIFIED || plan.rows || plan.count ||
            plan.aspect_binary32 || s->pages->open || s->render.owner) goto done;
        /* No submitted sprites and no page cache work in this original
         * camera pass. Still refuse if any scoped binding changes. */
        C3D_RenderTargetClear(s->offscreen->target,C3D_CLEAR_ALL,plan.clear_color,plan.clear_depth_stencil);
        ok=current(s,camera,g,epoch,frame,revision);
        goto done;
    }
    if (!plan.rows || !plan.count || plan.count>256u || !plan.aspect_binary32) goto done;
    for (uint32_t i=0;i<plan.count;++i) {
        const CupOpeningDrawRow3ds *r=&plan.rows[i];
        if (!r->projection || r->projection->camera!=camera->camera ||
            r->projection->generation!=g || r->projection->frame!=frame || !r->route || !r->mesh ||
            !r->mesh->mesh.vertices || r->mesh->mesh.vertices>s->scratch_capacity ||
            !cup_original_device_boot_opening_sprite(s->boot,g,epoch,frame,r->projection->renderer))
            goto done;
    }
    if (!cup_pica_pages_begin(s->pages,g,frame)) goto done;
    if (cup_pica_sprite_begin(&s->render,&s->ops.pipeline,s->ops.context,0)) {
        C3D_RenderTargetClear(s->offscreen->target,C3D_CLEAR_ALL,plan.clear_color,plan.clear_depth_stencil);
        uint32_t i;
        for (i=0;i<plan.count;++i) {
            const CupOpeningDrawRow3ds *r=&plan.rows[i];
            if (!current(s,camera,g,epoch,frame,revision) ||
                !cup_original_device_boot_submit_opening_mesh(s->boot,g,epoch,frame,r->projection,
                    plan.aspect_binary32,&r->mesh->mesh,r->route,r->mesh->material_ordinal,i,
                    s->scratch,s->scratch_capacity,s->ops.authorize,s->ops.context,s->pages,&s->render))
                break;
        }
        ok=cup_pica_sprite_end(&s->render) && i==plan.count && current(s,camera,g,epoch,frame,revision);
    }
    if (!cup_pica_pages_seal(s->pages,g)) ok=0;
done:
    s->busy=0;
    return ok;
}

int cup_opening_draw_3ds_settle(void *context,uint32_t g,uint32_t frame)
{
    CupOpeningDraw3ds *s=context;
    if (!s || s->owner!=s || s->busy || s->render.owner || !g || !frame ||
        !s->boot || g!=s->boot->generation || s->boot->session.frame!=frame ||
        !cup_opening_offscreen_3ds_device_done(s->offscreen,g,frame)) return 0;
    CupPicaPageCache *pages=s->pages;
    if (!pages || pages->busy || pages->open || pages->issued>frame ||
        (pages->owner && (pages->owner!=pages || pages->generation!=g))) return 0;
    if (pages->issued<frame)
        return pages->issued==pages->sealed && pages->sealed==pages->done;
    if (!pages->owner || pages->sealed!=frame) return 0;
    s->busy=1;
    const int ok=cup_pica_pages_ack(pages,g,frame);
    s->busy=0;
    return ok;
}
