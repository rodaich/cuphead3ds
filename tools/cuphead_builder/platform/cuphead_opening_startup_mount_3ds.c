#include "cuphead_opening_startup_mount_3ds.h"
#include "cuphead_object_arena.h"

static int submit_direct(void *opaque,const CupDeviceBeforeEffectCamera *cam)
{
    CupOpeningStartupMount3ds *m=opaque;
    CupOpeningOffscreen3ds *s=&m->surfaces->offscreen;
    if (m->direct_pending || !s->pending_frame || s->generation!=m->generation)
        return 0;
    m->direct_pending=s->pending_frame;
    return m->render_before_effect(m->observation_context,cam);
}

static int settle_direct(void *opaque,uint32_t generation,uint32_t frame)
{
    CupOpeningStartupMount3ds *m=opaque;
    if (!frame || frame!=m->direct_pending || generation!=m->generation ||
        !cup_opening_offscreen_3ds_device_done(&m->surfaces->offscreen,generation,frame) ||
        m->settle_before_effect(m->observation_context,generation,frame)!=1) return 0;
    m->direct_pending=0;
    return 1;
}

static int draw_before_effect(void *opaque,uint32_t g,uint32_t epoch,uint32_t frame)
{
    CupOpeningStartupMount3ds *m=opaque;
    if (!m || m->owner!=m || m->closed || m->unmounting || m->generation!=g || g!=cup_rt_generation() ||
        !m->services || m->services->draw_before_effect!=draw_before_effect ||
        m->services->draw_before_effect_context!=m || !m->draw || m->draw->owner!=m->draw ||
        m->draw->busy || !m->draw->boot || !m->surfaces || m->surfaces->owner!=m->surfaces ||
        m->surfaces->generation!=g || m->surfaces->busy || m->surfaces->scanout.busy ||
        m->surfaces->scanout.staged.frame || m->surfaces->registry!=&m->registry ||
        m->draw->offscreen!=&m->surfaces->offscreen || m->pass.owner!=&m->pass ||
        (!!m->observe_before_effect==!!m->render_before_effect)) return 0;
    if (m->render_before_effect)
        return !m->direct_pending &&
            cup_opening_offscreen_3ds_present_before_effect_fenced(&m->surfaces->offscreen,
                m->draw->boot,g,epoch,frame,submit_direct,settle_direct,m);
    return cup_opening_offscreen_3ds_present_observed_clear(&m->surfaces->offscreen,m->draw->boot,
        g,epoch,frame,m->observe_before_effect,m->observation_context);
}

int cup_original_opening_startup_mount_3ds(CupOpeningStartupMount3ds *m,
    CupOriginalDeviceBoot *boot,CupOriginalDeviceBootServices *svc,CupOpeningDraw3ds *draw,
    CupOpeningSurfaces3ds *surfaces,const CupOpeningStartupOps3ds *ops)
{
    const uint32_t g=cup_rt_generation();
    if (!m || !g || m->owner || m->unmounting || m->closed || m->observe_before_effect ||
        m->render_before_effect || m->settle_before_effect || m->direct_pending || m->file.owner || m->file.used || m->cache.generation ||
        m->pass.owner || m->registry.owner || m->lease.owner ||
        !boot || boot->owner || boot->attempted || !svc || svc->pipeline.boot.textures ||
        svc->draw_before_effect || svc->draw_before_effect_context ||
        !draw || draw->owner!=draw || draw->boot!=boot || draw->busy ||
        !surfaces || surfaces->owner!=surfaces || surfaces->generation!=g ||
        surfaces->busy || surfaces->registry || draw->offscreen!=&surfaces->offscreen ||
        !ops || !ops->context || !ops->describe || !ops->attest_plain || !ops->resolve ||
        !ops->unity || !ops->cpu || !ops->views || !ops->wrappers || !ops->capacity ||
        !cup_opening_startup_before_effect_valid(ops))
        return 0;
    const CupOpeningSceneFrameServices *opening=&svc->opening;
    if (opening->context || opening->compose || opening->active || opening->finish ||
        opening->unity || opening->cpu || opening->plain || opening->source_extent ||
        opening->use_boot_settings || opening->resources.context || opening->resources.check ||
        opening->effects || opening->effects_context || opening->camera_effect)
        return 0;
    m->owner=m;
    m->services=svc;
    m->draw=draw;
    m->surfaces=surfaces;
    m->generation=g;
    if (!cup_original_screen_fx_sd_mount(&m->file,g,ops->wrappers,ops->capacity,
                                         &m->cache,ops->views,&svc->pipeline.boot))
        return 0;
    if (cup_original_opening_camera_pass_3ds_mount(&m->pass,draw,surfaces,&m->registry,&m->lease,
            ops->describe,ops->attest_plain,ops->resolve,ops->context,ops->unity,ops->cpu,
            ops->views,&svc->opening)) {
        m->observation_context=ops->observation_context;
        m->observe_before_effect=ops->observe_before_effect;
        m->render_before_effect=ops->render_before_effect;
        m->settle_before_effect=ops->settle_before_effect;
        svc->draw_before_effect_context=m;
        svc->draw_before_effect=draw_before_effect;
        return 1;
    }
    (void)cup_start_fx_file_3ds_close(&m->file);
    return 0;
}

int cup_original_opening_startup_unmount_3ds(CupOpeningStartupMount3ds *m)
{
    if (!m || m->unmounting) return 0;
    if (!m->owner)
        return !m->generation && !m->registry.owner && !m->lease.owner && !m->pass.owner &&
            !m->file.owner && !m->file.file && !m->cache.generation;
    if (m->owner!=m) return 0;
    if (m->closed) return 1;
    CupOpeningDraw3ds *draw=m->draw;
    CupOpeningSurfaces3ds *surfaces=m->surfaces;
    CupOriginalDeviceBootServices *svc=m->services;
    if (!m->generation || m->generation!=cup_rt_generation() || !draw || draw->owner!=draw ||
        !draw->boot || draw->boot->session.busy || draw->boot->opening_drawing ||
        draw->boot->opening_frame.busy || !surfaces || surfaces->owner!=surfaces ||
        surfaces->generation!=m->generation || surfaces->busy || surfaces->scanout.busy ||
        surfaces->scanout.staged.frame || draw->offscreen!=&surfaces->offscreen || !svc ||
        (surfaces->registry && surfaces->registry!=&m->registry) ||
        (m->registry.owner && m->registry.owner!=&m->registry) ||
        (m->file.owner && (m->file.owner!=&m->file || m->file.generation!=m->generation)) ||
        (svc->pipeline.boot.textures && svc->pipeline.boot.textures!=&m->cache) ||
        ((m->observe_before_effect || m->render_before_effect) &&
         (svc->draw_before_effect!=draw_before_effect || svc->draw_before_effect_context!=m)))
        return 0;
    m->unmounting=1;
    const int ok=cup_opening_draw_3ds_drain(draw) && m->generation==cup_rt_generation() &&
        (!m->direct_pending || settle_direct(m,m->generation,m->direct_pending)) &&
        (!m->registry.owner || cup_opening_targets_3ds_unmount(&m->registry)) &&
        !surfaces->registry && !m->lease.owner &&
        (!m->file.owner || cup_start_fx_file_3ds_close(&m->file)) &&
        !m->file.file && !m->cache.generation && !svc->pipeline.boot.textures;
    if (ok) {
        if (m->observe_before_effect || m->render_before_effect) {
            svc->draw_before_effect=NULL;
            svc->draw_before_effect_context=NULL;
            m->observation_context=NULL;
            m->observe_before_effect=NULL;
            m->render_before_effect=NULL;
            m->settle_before_effect=NULL;
        }
        svc->opening=(CupOpeningSceneFrameServices){0};
        m->pass=(CupOpeningCameraPass3ds){0};
        m->closed=1;
    }
    m->unmounting=0;
    return ok;
}
