#include "cuphead_opening_startup_mount_3ds.h"
#include "cuphead_object_arena.h"

int cup_original_opening_startup_mount_3ds(CupOpeningStartupMount3ds *m,
    CupOriginalDeviceBoot *boot,CupOriginalDeviceBootServices *svc,CupOpeningDraw3ds *draw,
    CupOpeningSurfaces3ds *surfaces,const CupOpeningStartupOps3ds *ops)
{
    const uint32_t g=cup_rt_generation();
    if (!m || !g || m->file.owner || m->file.used || m->cache.generation ||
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
