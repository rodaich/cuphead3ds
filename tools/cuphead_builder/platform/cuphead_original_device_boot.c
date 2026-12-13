#include "cuphead_original_device_boot.h"
#include "cuphead_first_awake.h"
#include "cuphead_object_arena.h"

static int live(const CupOriginalDeviceBoot *d)
{
    return d && d->owner==d && d->generation==cup_rt_generation() && !d->session.failed;
}

int cup_original_device_boot_open(CupOriginalDeviceBoot *d,const CupOriginalDeviceBootServices *v)
{
    const uint32_t g=cup_rt_generation();
    const CupBootSceneStructureInfo *info=&cup_boot_scene_source_info;
    const CupSceneForestContract *forest=&cup_boot_scene_forest_contract;
    if (!d || d->owner || d->attempted || d->generation || !g || !v || !v->prepare || !v->input ||
        !v->draw || !v->excluded_by_dontsave || !v->root_slots || !v->order ||
        !info->root_count || info->root_count>info->owner_count || info->owner_count>info->component_count ||
        info->component_count>CUP_TITLE_FOREST_LIMIT || info->receiver_component_index>=info->component_count ||
        forest->build_index || info->component_count!=v->component_count || info->root_count!=v->root_count ||
        info->root_count!=forest->root_count || info->owner_count!=forest->owner_count ||
        info->component_count!=forest->component_count || cup_u_scene_membership_world_epoch(g)) return 0;
    d->attempted=1;
    CupBootStartPipelineServices pipe=v->pipeline;
    CupTitleSceneBackend backend;
    if (!cup_original_boot_session_bind_preloads(&d->session,&v->pipeline.preload,&pipe.preload) ||
        !cup_boot_start_pipeline_bind_original(&d->pipeline,g,&pipe) ||
        !cup_original_title_loader_bind(&d->title,&d->session,&v->title,&backend) ||
        !cup_boot_scene_materialize_structure(g,d->owners,info->owner_count,d->components,info->component_count))
        return 0;
    const CupVerifiedSceneForestInstance scene={g,0u,info->owner_count,info->component_count,d->owners,d->components,
        v->excluded_by_dontsave,v->order,v->order_context,v->root_slots,v->root_count};
    const CupOriginalBootFrameServices frames={v->context,cup_aot_06000d9b,v->input,v->draw};
    if (cup_rt_generation()!=g || v->prepare(v->context,&scene)!=1 || cup_rt_generation()!=g ||
        !cup_original_boot_session_open(&d->session,&d->pipeline,forest,&scene,
                                         info->receiver_component_index,&backend,&frames))
        return 0;
    d->generation=g;
    d->owner=d;
    return 1;
}

int cup_original_device_boot_tick(CupOriginalDeviceBoot *d,const Cup3dsHidSample *sample)
{
    return live(d) && cup_original_boot_session_step(&d->session,sample);
}

int cup_original_device_boot_load(CupOriginalDeviceBoot *d)
{
    if (!live(d)) return 0;
    const CupOriginalTitleLoadStep step=cup_original_title_loader_step(&d->title);
    return step==CUP_TITLE_LOADER_WAIT || step==CUP_TITLE_LOADER_ACTIVE;
}
