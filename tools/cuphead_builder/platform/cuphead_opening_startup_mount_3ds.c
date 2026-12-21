#include "cuphead_opening_startup_mount_3ds.h"
#include "cuphead_object_arena.h"

int cup_original_opening_startup_mount_3ds(CupOpeningStartupMount3ds *m,
    CupOriginalDeviceBoot *boot,CupOriginalDeviceBootServices *svc,CupOpeningDraw3ds *draw,
    CupOpeningSurfaces3ds *surfaces,const CupOpeningStartupOps3ds *ops)
{
    const uint32_t g=cup_rt_generation();
    if (!m || !g || m->owner || m->unmounting || m->closed || m->file.owner || m->file.used || m->cache.generation ||
        m->pass.owner || m->registry.owner || m->lease.owner ||
        !boot || boot->owner || boot->attempted || !svc || svc->pipeline.boot.textures ||
        !draw || draw->owner!=draw || draw->boot!=boot || draw->busy ||
        !surfaces || surfaces->owner!=surfaces || surfaces->generation!=g ||
        surfaces->busy || surfaces->registry || draw->offscreen!=&surfaces->offscreen ||
        !ops || !ops->context || !ops->describe || !ops->attest_plain || !ops->resolve ||
        !ops->unity || !ops->cpu || !ops->views || !ops->wrappers || !ops->capacity)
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
            ops->views,&svc->opening))
        return 1;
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
        (svc->pipeline.boot.textures && svc->pipeline.boot.textures!=&m->cache))
        return 0;
    m->unmounting=1;
    const int ok=cup_opening_draw_3ds_drain(draw) && m->generation==cup_rt_generation() &&
        (!m->registry.owner || cup_opening_targets_3ds_unmount(&m->registry)) &&
        !surfaces->registry && !m->lease.owner &&
        (!m->file.owner || cup_start_fx_file_3ds_close(&m->file)) &&
        !m->file.file && !m->cache.generation && !svc->pipeline.boot.textures;
    if (ok) {
        svc->opening=(CupOpeningSceneFrameServices){0};
        m->pass=(CupOpeningCameraPass3ds){0};
        m->closed=1;
    }
    m->unmounting=0;
    return ok;
}
