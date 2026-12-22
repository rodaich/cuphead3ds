#include "cuphead_original_device_boot.h"
#include "cuphead_first_awake.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_scene_view_state.h"
#if defined(__3DS__) && !defined(CUP_TITLE_PASS_TEST)
#define CUP_DEVICE_SCOPED_PRELOAD 1
#include "cuphead_boot_asset_databases.h"
#include "cuphead_boot_asset_loader.h"
#endif

static int live(const CupOriginalDeviceBoot *d)
{
    return d && d->owner==d && d->generation==cup_rt_generation() && !d->session.failed;
}

static int dlc(void *opaque,unsigned char **out)
{
    CupOriginalDeviceBoot *d=opaque;
    return live(d) && d->assets.dlc_load(d->assets.context,out)==1;
}

static int names(void *opaque,uint32_t type,const unsigned char *key,unsigned char **out)
{
    CupOriginalDeviceBoot *d=opaque;
    if (!live(d) || !out) return 0;
    const CupTitlePreloadCatalog *catalog=&cup_original_title_preload_catalog;
    if ((type!=catalog->rows[0].loader_tag && type!=catalog->rows[1].loader_tag) ||
        d->preload_ready(d->assets.context,type,catalog)!=1 || !live(d)) return 0;
#ifdef CUP_DEVICE_SCOPED_PRELOAD
    unsigned char *loader=0,*result=0;
    if (!cup_aot_boot_asset_loader_current(d->generation,type,&loader) ||
        cup_boot_scene_asset_loader_names(loader,type,key,&result)!=CUP_BOOT_SCENE_MAP_OK ||
        !cup_title_preload_names_bind_row(&d->preload_names,catalog,type,key,result) || !live(d))
        return 0;
    *out=result;
    return 1;
#else
    return cup_title_preload_names_lookup(&d->preload_names,type,key,out);
#endif
}

static int asset(void *opaque,uint32_t type,const unsigned char *key,unsigned char *option,unsigned char **out)
{
    CupOriginalDeviceBoot *d=opaque;
    return live(d) && d->assets.load_asset(d->assets.context,type,key,option,out)==1;
}

int cup_original_device_boot_opening_start_scope(const CupOriginalDeviceBoot *d,
    uint32_t g,uint32_t epoch,uint32_t frame)
{
    return live(d) && g && g==d->generation && epoch && epoch==d->session.boot_epoch &&
        epoch==cup_u_scene_membership_world_epoch(g) && frame && frame==d->session.frame &&
        frame==d->timing_frame && epoch==d->timing_epoch && d->input_scope_busy && d->session.busy &&
        d->session.phase==CUP_ORIGINAL_BOOT_OPENING && !d->opening_drawing &&
        d->opening_start_revision && d->opening_start_revision==cup_u_scene_membership_world_revision(g);
}

static int frame_input(void *opaque,const Cup3dsHidSample *sample)
{
    CupOriginalDeviceBoot *d=opaque;
    if (!live(d) || !d->session.busy || d->opening_start_revision ||
        d->frame_input(d->frame_context,sample)!=1 || !live(d)) return 0;
    if (d->session.phase!=CUP_ORIGINAL_BOOT_OPENING || !d->schedule_opening) return 1;
    const uint32_t g=sample->generation,e=d->session.boot_epoch,f=sample->frame;
    d->opening_start_revision=cup_u_scene_membership_world_revision(g);
    const int ok=cup_original_device_boot_opening_start_scope(d,g,e,f) &&
        d->schedule_opening(d->schedule_opening_context,g,e,f)==1 &&
        cup_original_device_boot_opening_start_scope(d,g,e,f);
    d->opening_start_revision=0;
    return ok;
}

static int title_frame_live(const CupOriginalDeviceBoot *d,uint32_t g,uint32_t epoch,uint32_t frame)
{
    return live(d) && g==d->generation && epoch && epoch==cup_u_scene_membership_world_epoch(g) &&
        frame && frame==d->session.frame && d->input_scope_busy && d->session.busy &&
        d->session.phase==CUP_ORIGINAL_BOOT_TITLE && cup_title_scene_request_is_active(&d->session.title);
}

int cup_original_device_boot_update_title(CupOriginalDeviceBoot *d,uint32_t g,uint32_t epoch,uint32_t frame)
{
    if (!title_frame_live(d,g,epoch,frame) || !d->title_update_scope || d->title_update_state) return 0;
    d->title_update_state=1u; /* consumes this opportunity even on refusal */
    const CupSceneForestContract *plan=&cup_title_scene_forest_contract;
    const CupVerifiedSceneForestInstance *scene=&d->title.scene;
    if (plan->build_index!=1u || !plan->components || scene->generation!=g ||
        !scene->loader_handle || scene->loader_handle!=d->title.ticket ||
        scene->component_count!=plan->component_count || scene->owner_count!=plan->owner_count ||
        scene->components!=d->title.components || scene->owners!=d->title.owners ||
        !scene->component_count || scene->component_count>CUP_TITLE_FOREST_LIMIT ||
        !scene->owner_count || scene->owner_count>CUP_TITLE_FOREST_LIMIT) return 0;
    unsigned char *receiver=0,*parent=0;
    for (uint32_t i=0;i<plan->component_count;++i) {
        const CupPrefabComponentSpec *row=plan->components+i;
        if (row->exact_native_tag!=CUP_START_SCREEN_TAG) continue;
        if (receiver || row->owner_index>=scene->owner_count ||
            !scene->components[i] || !scene->owners[row->owner_index]) return 0;
        receiver=scene->components[i];
        parent=scene->owners[row->owner_index];
    }
    unsigned char *owner=0;
    if (!receiver || !cup_u_read_component_gameobject(receiver,&owner) || owner!=parent) return 0;
    unsigned char *transform=cup_u_get_unique_exact_component(receiver,CUP_NATIVE_TRANSFORM);
    uint32_t active,enabled;
    if (!transform || !cup_u_scene_contains_live(g,receiver,CUP_START_SCREEN_TAG,transform) ||
        !cup_u_read_transform_owner_active_in_hierarchy(transform,CUP_NATIVE_TRANSFORM,&active) ||
        !cup_u_read_current_behaviour_enabled(receiver,&enabled)) return 0;
    const CupTitleUpdateCalls calls={&d->title_screen,cup_aot_title_update_read_state,cup_aot_title_update_screen};
    if (active && enabled && cup_aot_title_update_original(&calls,receiver)!=1) return 0;
    if (!title_frame_live(d,g,epoch,frame)) return 0;
    d->title_update_state=2u;
    return 1;
}

static int frame_draw(void *opaque,uint32_t g,uint32_t epoch,uint32_t frame,uint32_t scene)
{
    CupOriginalDeviceBoot *d=opaque;
    if (!live(d) || !d->session.busy || (d->opening_drawing || d->title_drawing) || g!=d->generation || frame!=d->session.frame ||
        epoch!=cup_u_scene_membership_world_epoch(g)) return 0;
    int ok=0;
    if (scene==0u && d->session.phase==CUP_ORIGINAL_BOOT_OPENING) {
        const CupBootStartFlow *flow=&d->pipeline.flow;
        if (flow->owner!=flow || flow->failed || flow->busy || flow->generation!=g ||
            flow->frame!=frame || flow->parent_frame!=frame || flow->grain.failed) return 0;
        d->opening_drawing=1;
        unsigned char *receiver=0;
        if (cup_opening_scene_frame_receiver(&d->opening_frame,&receiver)) {
            if (receiver || d->opening_frame.last_frame)
                ok=cup_opening_scene_frame_draw(&d->opening_frame,g,epoch,frame,scene);
            else {
                const uint32_t revision=cup_u_scene_membership_world_revision(g);
                d->before_effect_revision=revision;
                ok=revision && d->draw_before_effect(d->draw_before_effect_context,g,epoch,frame)==1 &&
                    live(d) && revision==cup_u_scene_membership_world_revision(g) &&
                    cup_opening_scene_frame_receiver(&d->opening_frame,&receiver) && !receiver;
                d->before_effect_revision=0;
            }
        }
        d->opening_drawing=0;
    } else if (scene==1u && d->session.phase==CUP_ORIGINAL_BOOT_TITLE) {
        if (!title_frame_live(d,g,epoch,frame) || d->title_update_scope || d->title_update_state) return 0;
        d->title_update_scope=1u;
        const int scheduled=d->schedule_title(d->frame_context,g,epoch,frame);
        const uint8_t dispatched=d->title_update_state;
        d->title_update_scope=0u;
        d->title_update_state=0u;
        if (scheduled!=1 || dispatched!=2u || !title_frame_live(d,g,epoch,frame)) return 0;
        const CupDeviceTitleAudio *audio=&d->title_audio;
        const uint32_t revision=cup_u_scene_membership_world_revision(g);
        if (audio->tick &&
            (audio->tick(audio->context,g,epoch,frame)!=1 || !live(d) ||
             !d->session.busy || d->session.phase!=CUP_ORIGINAL_BOOT_TITLE ||
             d->session.frame!=frame || epoch!=cup_u_scene_membership_world_epoch(g) ||
             revision!=cup_u_scene_membership_world_revision(g) ||
             !cup_title_scene_request_is_active(&d->session.title))) return 0;
        d->title_drawing=1;
        ok=d->draw_title(d->frame_context,g,epoch,frame)==1;
        d->title_drawing=0;
        ok=ok && cup_title_scene_request_is_active(&d->session.title);
    }
    return ok && live(d) && epoch==cup_u_scene_membership_world_epoch(g);
}

int cup_original_device_boot_open(CupOriginalDeviceBoot *d,const CupOriginalDeviceBootServices *v)
{
    const uint32_t g=cup_rt_generation();
    const CupBootSceneStructureInfo *info=&cup_boot_scene_source_info;
    const CupSceneForestContract *forest=&cup_boot_scene_forest_contract;
    if (!d || d->owner || d->attempted || d->generation || !g || !v || !v->prepare || !v->input || !v->select_input ||
        !v->draw_before_effect || !v->draw_title || !v->schedule_title ||
        !v->title_screen.play || !v->title_screen.load_scene || !v->preload_ready || !v->pipeline.preload.dlc_load || !v->pipeline.preload.load_asset ||
        v->pipeline.preload.preload_names || v->pipeline.preload.load_scene_async || !v->excluded_by_dontsave || !v->root_slots || !v->order ||
        (!!v->title_audio.tick!=!!v->title_audio.retire) ||
        (!!v->title_audio.tick!=!!v->title_audio.context) ||
        !info->root_count || info->root_count>info->owner_count || info->owner_count>info->component_count ||
        info->component_count>CUP_TITLE_FOREST_LIMIT || info->receiver_component_index>=info->component_count ||
        forest->build_index || info->component_count!=v->component_count || info->root_count!=v->root_count ||
        info->root_count!=forest->root_count || info->owner_count!=forest->owner_count ||
        info->component_count!=forest->component_count || cup_u_scene_membership_world_epoch(g)) return 0;
#ifdef __3DS__
    /* The checked original device path must keep CheckResources independent
       of drawing and cannot fall back to a fixture render capability. */
    if (!v->schedule_opening || !v->opening.resources.check || !v->opening.resources.context ||
        !v->opening.effects || !v->opening.effects_context || !v->opening.camera_effect) return 0;
#endif
    d->attempted=1;
    CupBootStartPipelineServices pipe=v->pipeline;
    CupTitleSceneBackend backend;
    d->assets=v->pipeline.preload;
    d->preload_ready=v->preload_ready;
    d->opening_services=v->opening;
    d->frame_context=v->context;
    d->frame_input=v->input;
    d->schedule_opening=v->schedule_opening;
    d->schedule_opening_context=v->schedule_opening_context?v->schedule_opening_context:v->context;
    d->select_input=v->select_input;
    d->draw_before_effect=v->draw_before_effect;
    d->draw_before_effect_context=v->draw_before_effect_context?v->draw_before_effect_context:v->context;
    d->draw_title=v->draw_title;
    d->schedule_title=v->schedule_title;
    d->title_screen=v->title_screen;
    d->title_screen.set_enabled=cup_aot_title_set_enabled;
    d->title_audio=v->title_audio;
    const CupStartPreload authored={d,dlc,names,asset,0};
#ifndef CUP_DEVICE_SCOPED_PRELOAD
    /* Detached arrays are for the host integration fixture only. */
    if (!cup_title_preload_names_open(&d->preload_names,&cup_original_title_preload_catalog))
        return 0;
#endif
    if (!cup_original_boot_session_bind_preloads(&d->session,&authored,&pipe.preload) ||
        !cup_boot_start_pipeline_bind_original(&d->pipeline,g,&pipe) ||
        !cup_opening_scene_frame_bind(&d->opening_frame,&d->pipeline.flow,&d->opening_services) ||
        !cup_original_title_loader_bind(&d->title,&d->session,&v->title,&backend) ||
        !cup_boot_scene_materialize_structure(g,d->owners,info->owner_count,d->components,info->component_count))
        return 0;
    const CupVerifiedSceneForestInstance scene={g,0u,info->owner_count,info->component_count,d->owners,d->components,
        v->excluded_by_dontsave,v->order,v->order_context,v->root_slots,v->root_count};
    const CupOriginalBootFrameServices frames={d,cup_aot_06000d9b,frame_input,frame_draw};
    if (cup_rt_generation()!=g ||
        !cup_original_boot_bind_sprites(&d->opening_sprites,&scene,v->opening_sprite_links,
            v->opening_sprite_capacity,v->opening_resolve_asset,v->opening_resolve_context) ||
        v->prepare(v->context,&scene)!=1 || cup_rt_generation()!=g ||
        !cup_original_boot_session_open(&d->session,&d->pipeline,forest,&scene,
                                         info->receiver_component_index,&backend,&frames))
        return 0;
    d->generation=g;
    d->owner=d;
    return 1;
}

typedef struct {
    CupOriginalDeviceBoot *boot;
    const Cup3dsHidSample *sample;
} CupDeviceBootFrame;

int cup_original_device_boot_read_frame_timing(const CupOriginalDeviceBoot *d,
    uint32_t generation,uint32_t frame,CupDeviceBootFrameTiming *out)
{
    if (!out || !live(d) || !d->input_scope_busy || !d->session.busy ||
        generation!=d->generation || !frame || frame!=d->session.frame ||
        frame!=d->timing_frame || !d->timing_epoch ||
        d->timing_epoch!=cup_u_scene_membership_world_epoch(generation)) return 0;
    *out=d->timing;
    return 1;
}

static int dispatch_input_frame(void *opaque,uint32_t frame)
{
    CupDeviceBootFrame *f=opaque;
    if (!f || !live(f->boot) || !f->boot->input_scope_busy || frame!=f->sample->frame) return 0;
    CupOriginalDeviceBoot *d=f->boot;
    d->timing=(CupDeviceBootFrameTiming){f->sample->system_tick,f->sample->elapsed_ticks};
    d->timing_epoch=cup_u_scene_membership_world_epoch(d->generation);
    d->timing_frame=frame;
    const int ok=cup_original_boot_session_step(&d->session,f->sample);
    d->timing_frame=0;
    d->timing_epoch=0;
    return ok;
}

int cup_original_device_boot_tick(CupOriginalDeviceBoot *d,const Cup3dsHidSample *sample)
{
    if (!live(d) || !sample || !d->select_input || d->input_scope_busy || d->session.busy ||
        !sample->generation || sample->generation!=d->generation || sample->frame<=d->session.frame ||
        sample->elapsed_ticks>sample->system_tick)
        return 0;

    const Cup3dsHidSample stable=*sample;
    const uint32_t phase=d->session.phase, previous=d->session.frame;
    const uint32_t epoch=cup_u_scene_membership_world_epoch(d->generation);
    CupDeviceBootDigitalInput digital={0};
    d->input_scope_busy=1;
    const int mode=d->select_input(d->frame_context,&stable,phase,&digital);
    int ok=0;
    if (live(d) && d->session.phase==phase && d->session.frame==previous &&
        epoch && epoch==cup_u_scene_membership_world_epoch(d->generation)) {
        CupDeviceBootFrame frame={d,&stable};
        if (mode==CUP_DEVICE_BOOT_INPUT_DIGITAL) {
            ok=cup_3ds_rewired_digital_step(&stable,digital.profile,digital.mapping,digital.count,
                dispatch_input_frame,&frame);
        } else if (mode==CUP_DEVICE_BOOT_INPUT_NO_REWIRED && phase!=CUP_ORIGINAL_BOOT_TITLE &&
                   !digital.profile && !digital.mapping && !digital.count) {
            ok=dispatch_input_frame(&frame,stable.frame);
        }
    }
    d->input_scope_busy=0;
    if (!ok) d->session.failed=1;
    return ok && live(d);
}

int cup_original_device_boot_load(CupOriginalDeviceBoot *d)
{
    if (!live(d) || d->input_scope_busy || d->session.busy) return 0;
    const CupOriginalTitleLoadStep step=cup_original_title_loader_step(&d->title);
    return step==CUP_TITLE_LOADER_WAIT || step==CUP_TITLE_LOADER_ACTIVE;
}

int cup_original_device_boot_before_effect_camera(const CupOriginalDeviceBoot *d,
    uint32_t g,uint32_t epoch,uint32_t frame,CupDeviceBeforeEffectCamera *out)
{
    const CupSceneForestContract *plan=&cup_boot_scene_forest_contract;
    if (!out || !live(d) || !g || g!=d->generation || !epoch || epoch!=d->session.boot_epoch ||
        epoch!=cup_u_scene_membership_world_epoch(g) || !frame || frame!=d->session.frame ||
        d->session.phase!=CUP_ORIGINAL_BOOT_OPENING || !d->session.busy || !d->opening_drawing ||
        !d->before_effect_revision || d->before_effect_revision!=cup_u_scene_membership_world_revision(g) ||
        plan->build_index || !plan->components || plan->component_count>CUP_TITLE_FOREST_LIMIT ||
        plan->owner_count>CUP_TITLE_FOREST_LIMIT) return 0;
    unsigned char *receiver=NULL;
    if (!cup_opening_scene_frame_receiver(&d->opening_frame,&receiver) || receiver) return 0;
    const unsigned char *camera=NULL;
    unsigned char *owner=NULL;
    for (uint32_t i=0;i<plan->component_count;++i) {
        const CupPrefabComponentSpec *row=plan->components+i;
        if (row->exact_native_tag!=CUP_NATIVE_CAMERA) continue;
        if (camera || row->owner_index>=plan->owner_count || !d->components[i] ||
            i!=cup_boot_camera_render_source.component_index) return 0;
        camera=d->components[i];
        owner=d->owners[row->owner_index];
    }
    unsigned char *actual=NULL;
    if (!camera || !owner || !cup_u_read_component_gameobject(camera,&actual) || actual!=owner) return 0;
    const unsigned char *transform=cup_u_get_transform(owner,CUP_NATIVE_TRANSFORM);
    uint32_t active=0;
    CupCameraAuthoredState view;
    if (!transform || !cup_u_scene_contains_live(g,camera,CUP_NATIVE_CAMERA,transform) ||
        !cup_u_read_camera_state(camera,&view) || view.enabled!=1u ||
        !cup_u_read_transform_owner_active_in_hierarchy(transform,CUP_NATIVE_TRANSFORM,&active) || active!=1u ||
        !live(d) || epoch!=cup_u_scene_membership_world_epoch(g) ||
        d->before_effect_revision!=cup_u_scene_membership_world_revision(g)) return 0;
    *out=(CupDeviceBeforeEffectCamera){camera,owner,transform,d->before_effect_revision,
        &cup_boot_camera_render_source.authored,view};
    return 1;
}

const CupBoundSpriteLinks *cup_original_device_boot_opening_sprite(const CupOriginalDeviceBoot *d,
    uint32_t g,uint32_t epoch,uint32_t frame,const unsigned char *renderer)
{
    unsigned char *owner=0;
    if (!live(d) || !d->opening_drawing || !d->session.busy || d->session.phase!=CUP_ORIGINAL_BOOT_OPENING ||
        !g || g!=d->generation || !epoch || epoch!=d->session.boot_epoch ||
        epoch!=cup_u_scene_membership_world_epoch(g) || !frame || frame!=d->session.frame ||
        !cup_u_read_component_gameobject(renderer,&owner) || !owner ||
        !cup_u_scene_contains_live(g,renderer,CUP_NATIVE_SPRITE_RENDERER,
                                   cup_u_get_transform(owner,CUP_NATIVE_TRANSFORM))) return 0;
    return cup_boot_sprites_read(&d->opening_sprites,renderer);
}

const CupBoundSpriteLinks *cup_original_device_boot_title_sprite(const CupOriginalDeviceBoot *d,
    uint32_t g,uint32_t epoch,uint32_t frame,const unsigned char *renderer)
{
    unsigned char *owner=0;
    if (!live(d) || !d->title_drawing || !d->session.busy || d->session.phase!=CUP_ORIGINAL_BOOT_TITLE ||
        !g || g!=d->generation || !epoch || epoch!=d->session.title.published_epoch ||
        !frame || frame!=d->session.frame || !cup_title_scene_request_is_active(&d->session.title) ||
        !cup_u_read_component_gameobject(renderer,&owner) || !owner ||
        !cup_u_scene_contains_live(g,renderer,CUP_NATIVE_SPRITE_RENDERER,
                                   cup_u_get_transform(owner,CUP_NATIVE_TRANSFORM))) return 0;
    return cup_title_sprites_read(&d->title.sprites,d->title.ticket,renderer);
}

static bool opening_sprite_draw_valid(const CupOriginalDeviceBoot *d,uint32_t g,uint32_t epoch,
    uint32_t frame,uint32_t revision,const unsigned char *transform,const CupPicaSpriteDraw *draw)
{
    uint32_t active=0;
    CupSpriteRendererAppearance appearance;
    const CupBoundSpriteLinks *actual=cup_original_device_boot_opening_sprite(d,g,epoch,frame,draw->renderer);
    return actual && actual==draw->links && revision &&
        revision==cup_u_scene_membership_world_revision(g) &&
        cup_u_scene_contains_live(g,draw->renderer,CUP_NATIVE_SPRITE_RENDERER,transform) &&
        cup_u_read_transform_owner_active_in_hierarchy(transform,CUP_NATIVE_TRANSFORM,&active) && active==1 &&
        cup_u_read_sprite_renderer_appearance(draw->renderer,&appearance) && appearance.enabled==1 &&
        draw->order!=UINT32_MAX && cup_pica_sprite_check_draw(draw);
}

bool cup_original_device_boot_prepare_sprite_page(CupOriginalDeviceBoot *d,uint32_t g,
    uint32_t epoch,uint32_t frame,const unsigned char *transform,const CupStageSpritePageRoute *route,
    uint32_t page,const CupPicaSpriteDraw *draw,CupOpeningSpriteAuthority authority,void *context,
    CupPicaPageCache *cache,CupPicaPageTicket *out)
{
    if (!d || d->opening_sprite_preparing || !draw || !route || !out || !authority ||
        !cache || cache->owner!=cache || cache->generation!=g || !cache->open ||
        cache->issued!=frame || page>=256u || route->alpha.file || route->alpha.path_lo ||
        route->alpha.path_hi || !route->color.file || !(route->color.path_lo || route->color.path_hi))
        return false;
    const uint32_t revision=cup_u_scene_membership_world_revision(g);
    if (!opening_sprite_draw_valid(d,g,epoch,frame,revision,transform,draw)) return false;
    const uint32_t checkpoint=cup_rt_allocation_checkpoint();
    CupPicaPageTicket ticket;
    d->opening_sprite_preparing=1;
    const bool accepted=authority(context,g,epoch,frame,revision,route,page,draw) &&
        checkpoint==cup_rt_allocation_checkpoint() && cache->issued==frame &&
        opening_sprite_draw_valid(d,g,epoch,frame,revision,transform,draw) &&
        cup_u_acquire_stage_sprite_page(route,draw->links,draw->renderer,draw->sprite,
                                       CUP_STAGE_SPRITE_COLOR,page,cache,&ticket) &&
        ticket.frame==frame && checkpoint==cup_rt_allocation_checkpoint() &&
        opening_sprite_draw_valid(d,g,epoch,frame,revision,transform,draw) &&
        cup_pica_pages_ticket_slot(cache,&ticket);
    d->opening_sprite_preparing=0;
    if (accepted) *out=ticket;
    return accepted;
}

#ifdef __3DS__
bool cup_original_device_boot_submit_sprite(CupOriginalDeviceBoot *d,uint32_t g,
    uint32_t epoch,uint32_t frame,const unsigned char *transform,const CupStageSpritePageRoute *route,
    uint32_t page,const CupPicaSpriteDraw *draw,CupOpeningSpriteAuthority authority,void *context,
    CupPicaPageCache *cache,CupPicaSpriteFrame *render)
{
    CupPicaPageTicket ticket;
    if (!render || render->owner!=render || render->submitting || !draw ||
        render->next_order!=draw->order ||
        !cup_original_device_boot_prepare_sprite_page(d,g,epoch,frame,transform,route,page,draw,
                                                      authority,context,cache,&ticket))
        return false;
    d->opening_sprite_preparing=1;
    const bool submitted=cup_pica_sprite_submit_on_page(render,draw,cache,&ticket);
    d->opening_sprite_preparing=0;
    return submitted;
}

bool cup_original_device_boot_submit_opening_mesh(CupOriginalDeviceBoot *d,uint32_t g,uint32_t epoch,
    uint32_t frame,const CupSpriteOrthoProjection *view,uint32_t aspect,const CupOpeningPageMesh *mesh,
    const CupStageSpritePageRoute *route,uint32_t ordinal,uint32_t order,
    CupPicaSpriteVertex *vertices,uint32_t capacity,CupOpeningSpriteAuthority authority,void *context,
    CupPicaPageCache *cache,CupPicaSpriteFrame *render)
{
    if (!d || d->opening_sprite_preparing || !view || view->generation!=g ||
        !render || render->owner!=render || render->submitting || render->next_order!=order)
        return false;
    const CupBoundSpriteLinks *links=cup_original_device_boot_opening_sprite(d,g,epoch,frame,view->renderer);
    CupPicaSpriteDraw packet;
    return links && cup_u_prepare_opening_sprite_packet(view,frame,aspect,mesh,route,links,ordinal,order,
                              vertices,capacity,&packet) &&
        cup_original_device_boot_submit_sprite(d,g,epoch,frame,view->renderer_transform,route,mesh->page.page,
                              &packet,authority,context,cache,render);
}

bool cup_original_device_boot_draw_title_sprites(CupOriginalDeviceBoot *d,uint32_t g,uint32_t epoch,
    uint32_t frame,CupTitlePicaSession *pages,CupPicaSpriteFrame *gpu,const CupPicaSpriteDrawOps *pipeline,
    void *pipeline_context,uint32_t first_order,uint32_t width,uint32_t height,
    const CupDeviceTitleSpriteDraw *items,uint32_t count,CupPicaSpriteVertex *vertices,uint32_t capacity,
    CupTitlePicaDrawAuthority authority,void *authority_context)
{
    if (!live(d) || d->title_sprite_pass || !pages || pages->title!=&d->session.title ||
        !gpu || gpu->owner || gpu->submitting || gpu->unit0_bound ||
        !pipeline || !authority || !width || !height || !items || !count ||
        count>CUP_TITLE_FOREST_LIMIT || first_order>UINT32_MAX-count || !vertices || !capacity)
        return false;
    const CupSpriteOrthoProjection *first=items[0].view;
    if (!first) return false;
    /* Reject stale/mixed cameras and unbound original renderers before any
     * command; per-draw verification still runs inside the real cache pass. */
    for (uint32_t i=0;i<count;++i) {
        const CupSpriteOrthoProjection *v=items[i].view;
        if (!v || !items[i].mesh || v->generation!=g || v->frame!=frame ||
            v->width!=width || v->height!=height || v->camera!=first->camera ||
            v->camera_transform!=first->camera_transform ||
            !cup_original_device_boot_title_sprite(d,g,epoch,frame,v->renderer)) return false;
        for (unsigned row=0;row<3;++row)
            for (unsigned col=0;col<4;++col)
                if (v->world_to_gpu_clip[row][col]!=first->world_to_gpu_clip[row][col]) return false;
    }
    d->title_sprite_pass=1;
    if (!cup_title_pica_begin(pages,frame)) {
        d->title_sprite_pass=0;
        return false;
    }
    bool ok=cup_pica_sprite_begin(gpu,pipeline,pipeline_context,first_order);
    const bool began=ok;
    for (uint32_t i=0;i<count && ok;++i) {
        const CupSpriteOrthoProjection *v=items[i].view;
        const CupBoundSpriteLinks *links=cup_original_device_boot_title_sprite(d,g,epoch,frame,v->renderer);
        ok=links && cup_title_pica_submit_projected(pages,v,width,height,items[i].mesh,links,
                               first_order+i,vertices,capacity,authority,authority_context,gpu);
    }
    const bool detached=!began || cup_pica_sprite_end(gpu);
    const bool sealed=cup_title_pica_seal(pages);
    d->title_sprite_pass=0;
    return ok && detached && sealed && live(d);
}
#endif
