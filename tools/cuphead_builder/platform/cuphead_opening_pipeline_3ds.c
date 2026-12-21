#include "cuphead_opening_pipeline_3ds.h"

static int open_texture(CupOpeningRt3ds *rt,const CupOpeningRasterSurface *rows,
    CupOpeningPipelineTexture3ds v)
{
    return cup_opening_rt_3ds_open(rt,rows,v.format,v.proof,v.filter,v.wrap_u,v.wrap_v);
}

static int schedule_opening(void *opaque,uint32_t g,uint32_t epoch,uint32_t frame)
{
    CupOpeningPipeline3ds *p=opaque;
    if (!p || p->owner!=p || p->busy || !p->ready || p->closed ||
        !p->mount.draw || !p->start_services || !p->start_order ||
        p->start_services->schedule_opening!=schedule_opening ||
        p->start_services->schedule_opening_context!=p || frame<=p->scheduled_frame)
        return 0;
    CupOriginalDeviceBoot *boot=p->mount.draw->boot;
    CupOpeningCameraLifecycle *l=p->start_lifecycle;
    if (!l || l->owner!=l || l!=p->effects.chain.lifecycle || l->generation!=g || l->failed || l->dispatching ||
        !cup_original_device_boot_opening_start_scope(boot,g,epoch,frame))
        return 0;
    CupOpeningStartBatch3ds batch={0};
    p->scheduled_frame=frame;
    p->busy=1;
    const int known=p->start_order(p->start_context,l,g,epoch,frame,&batch);
    p->busy=0;
    if (known!=1 || batch.count>2u ||
        (batch.count<2u && batch.events[1]) || (!batch.count && batch.events[0]) ||
        (batch.count && !l->activated) ||
        !cup_original_device_boot_opening_start_scope(boot,g,epoch,frame))
        return 0;
    uint32_t seen=0;
    for (uint32_t i=0;i<batch.count;++i) {
        const uint32_t event=batch.events[i];
        if ((event!=CUP_OPENING_START_GRAIN && event!=CUP_OPENING_START_BLUR) || (seen&event))
            return 0;
        seen|=event;
    }
    for (uint32_t i=0;i<batch.count;++i)
        if (!cup_opening_pipeline_3ds_start(p,l,g,epoch,frame,batch.events[i])) return 0;
    return 1;
}

int cup_opening_pipeline_3ds_open(CupOpeningPipeline3ds *p,CupOriginalDeviceBoot *boot,
    CupOriginalDeviceBootServices *services,CupOpeningDraw3ds *draw,CupOpeningSurfaces3ds *surfaces,
    const CupOpeningPipelineOps3ds *ops)
{
    if (!p || p->owner || !boot || boot->attempted || !services || !surfaces ||
        surfaces->owner!=surfaces || !ops || !ops->lifecycle || !ops->start_order || ops->mount.resolve ||
        services->schedule_opening || services->schedule_opening_context ||
        !cup_opening_startup_before_effect_valid(&ops->mount) ||
        ops->effects.describe_target || ops->effects.set_target_filter || ops->effects.target_context)
        return 0;
    p->owner=p;
    p->busy=1;
    CupOpeningStartupOps3ds mount=ops->mount;
    CupOpeningEffectRenderer3ds renderer=ops->effects;
    CupOpeningChainOps chain={0};
    const CupOpeningRasterSurface source={.rgba=surfaces->rows,
        .width=CUP_OPENING_SCANOUT_W,.height=CUP_OPENING_SCANOUT_H,
        .stride=CUP_OPENING_SCANOUT_W*4u,.bytes=surfaces->rows_bytes};
    const int route=cup_opening_rt_camera_3ds_bind(&p->camera,&p->bank,mount.context,
        mount.describe,mount.attest_plain);
    mount.context=&p->camera;
    mount.describe=cup_opening_rt_camera_3ds_describe;
    mount.attest_plain=cup_opening_rt_camera_3ds_attest;
    mount.resolve=cup_opening_rt_camera_3ds_resolve;
    p->ready=route &&
        open_texture(&p->source,&source,ops->source_state) &&
        open_texture(&p->intermediate,&ops->intermediate,ops->intermediate_state) &&
        open_texture(&p->terminal,&surfaces->destination,ops->terminal_state) &&
        cup_original_opening_startup_mount_3ds(&p->mount,boot,services,draw,surfaces,&mount) &&
        cup_opening_rt_bank_3ds_bind_mounted(&p->bank,&p->mount.registry,
            &p->source,&p->intermediate,&p->terminal) &&
        cup_opening_rt_camera_3ds_effect_renderer(&p->camera,&renderer) &&
        cup_opening_effect_targets_3ds_bind_live(&p->targets,&p->mount.pass,&p->mount.registry,
            p->intermediate.wrapper,&p->intermediate.rows,&renderer,&chain) &&
        cup_original_opening_effects_3ds_bind(&p->effects,&p->mount.pass,
            ops->lifecycle,&chain,&services->opening);
    if (p->ready) {
        p->start_services=services;
        p->start_lifecycle=ops->lifecycle;
        p->start_order=ops->start_order;
        p->start_context=ops->start_context;
        services->schedule_opening=schedule_opening;
        services->schedule_opening_context=p;
    }
    p->busy=0;
    return p->ready;
}

int cup_opening_pipeline_3ds_close(CupOpeningPipeline3ds *p)
{
    if (!p || p->busy) return 0;
    if (!p->owner) return 1;
    if (p->owner!=p) return 0;
    if (p->closed) return 1;
    if (p->targets.busy || p->targets.leased || p->effects.chain.busy ||
        p->mount.pass.busy || p->mount.pass.targets.frame ||
        (p->start_services && (p->start_services->schedule_opening!=schedule_opening ||
            p->start_services->schedule_opening_context!=p))) return 0;
    p->busy=1;
    /* The mount drains transfers and revokes the exact published service
       table before the registry and its managed wrappers are retired. */
    const int ok=cup_original_opening_startup_unmount_3ds(&p->mount) &&
        (!p->bank.owner || cup_opening_rt_bank_3ds_unbind(&p->bank)) &&
        (!p->terminal.owner || cup_opening_rt_3ds_close(&p->terminal)) &&
        (!p->intermediate.owner || cup_opening_rt_3ds_close(&p->intermediate)) &&
        (!p->source.owner || cup_opening_rt_3ds_close(&p->source));
    p->ready=0;
    if (ok && p->start_services) {
        p->start_services->schedule_opening=0;
        p->start_services->schedule_opening_context=0;
        p->start_services=0;
    }
    p->closed=ok;
    p->busy=0;
    return ok;
}

int cup_opening_pipeline_3ds_start(CupOpeningPipeline3ds *p,CupOpeningCameraLifecycle *l,
    uint32_t g,uint32_t epoch,uint32_t frame,uint32_t event)
{
    if (!p || p->owner!=p || p->busy || !p->ready || p->closed ||
        !l || l!=p->effects.chain.lifecycle || l->owner!=l ||
        p->mount.owner!=&p->mount || !p->mount.draw || p->mount.draw->owner!=p->mount.draw) return 0;
    CupOriginalDeviceBoot *boot=p->mount.draw->boot;
    const CupOpeningOffscreen3ds *s=p->mount.draw->offscreen;
    if (!s || s!=p->mount.pass.offscreen || s->owner!=s || s->busy ||
        s->camera!=l->instance || !cup_original_device_boot_opening_start_scope(boot,g,epoch,frame))
        return 0;
    p->busy=1;
    int ok=0;
    if (event==CUP_OPENING_START_GRAIN)
        ok=cup_opening_camera_lifecycle_start(l,s->awake,s->layout,g,epoch,frame,l->effect)==1;
    else if (event==CUP_OPENING_START_BLUR)
        ok=cup_opening_camera_lifecycle_blur_start(l,s->awake,s->layout,g,epoch,frame,l->blur)==1;
    p->busy=0;
    return ok && cup_original_device_boot_opening_start_scope(boot,g,epoch,frame);
}
