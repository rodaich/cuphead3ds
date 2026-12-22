#include "cuphead_device_title_music_3ds.h"
#include "cuphead_object_arena.h"
#include "cuphead_boot_asset_loader.h"
#include "cuphead_unity_objects.h"

static int frame_live(const CupDeviceTitleMusic3ds *m,uint32_t frame)
{
    if (!m || m->owner!=m || !m->boot || !m->generation || m->generation!=cup_rt_generation() ||
        m->boot->session.phase!=CUP_ORIGINAL_BOOT_OPENING) return 0;
    const CupBootStartFlow *flow=&m->boot->pipeline.flow;
    CupDeviceBootFrameTiming timing;
    return flow->owner==flow && flow->busy && !flow->failed &&
        flow->generation==m->generation && flow->frame==frame &&
        cup_original_device_boot_read_frame_timing(m->boot,m->generation,frame,&timing);
}

static int dlc(void *opaque,unsigned char **out)
{
    CupDeviceTitleMusic3ds *m=opaque;
    if (!m || m->owner!=m || !m->boot || m->busy || !out ||
        !frame_live(m,m->boot->timing_frame)) return 0;
    m->busy=1;
    const uint32_t frame=m->boot->timing_frame;
    unsigned char *result=0;
    const int ok=m->upstream.dlc_load(m->upstream.context,&result)==1 && frame_live(m,frame);
    m->busy=0;
    if (ok) *out=result;
    return ok;
}

static int preload_ready(void *opaque,uint32_t type,const CupTitlePreloadCatalog *catalog)
{
    CupDeviceTitleMusic3ds *m=opaque;
    if (!m || m->owner!=m || !m->boot || m->busy || !catalog ||
        !frame_live(m,m->boot->timing_frame)) return 0;
    const uint32_t frame=m->boot->timing_frame;
    unsigned char *original=0,*current=0,*owner=0;
    if ((type!=CUP_BOOT_MUSIC_LOADER && type!=CUP_BOOT_ATLAS_LOADER) ||
        !cup_aot_boot_asset_loader_current(m->generation,type,&original) ||
        !original || !cup_u_read_component_gameobject(original,&owner)) return 0;
    m->busy=1;
    const int ok=m->upstream_ready(m->upstream.context,type,catalog)==1 && frame_live(m,frame) &&
        cup_aot_boot_asset_loader_current(m->generation,type,&current) && current==original &&
        cup_u_read_component_gameobject(original,&owner);
    m->busy=0;
    return ok;
}

static int start_music(CupDeviceTitleMusic3ds *m,uint32_t frame,const unsigned char *key,
    unsigned char *option,unsigned char **out)
{
    const CupTitlePreloadNames *names=&m->boot->preload_names;
    uint32_t ordinal;
    unsigned char *loader=0;
    if (!cup_title_preload_names_ordinal(names,CUP_BOOT_MUSIC_LOADER,key,&ordinal) ||
        !cup_aot_boot_music_loader_current(0,&loader)) return 0;
    if (!m->preload.owner) {
        CupTitleAudioSdQueue *q=0;
        if (m->activate(m->context,names,&q)!=1 || !frame_live(m,frame) ||
            !q || q->owner!=q || !q->pending || q->pending->names!=names ||
            q->pending->loader!=loader ||
            !cup_title_music_preload_bind(&m->preload,q,&m->engine)) return 0;
    }
    return cup_title_music_preload_tick(&m->preload,frame) && frame_live(m,frame) &&
        cup_title_music_preload_start(&m->preload,frame,key,option,out);
}

static int asset(void *opaque,uint32_t type,const unsigned char *key,
    unsigned char *option,unsigned char **out)
{
    CupDeviceTitleMusic3ds *m=opaque;
    if (!m || m->owner!=m || !m->boot || m->busy || !out ||
        !frame_live(m,m->boot->timing_frame)) return 0;
    m->busy=1;
    const uint32_t frame=m->boot->timing_frame;
    unsigned char *result=0;
    const int ok=(type==CUP_BOOT_MUSIC_LOADER ? start_music(m,frame,key,option,&result) :
        m->upstream.load_asset(m->upstream.context,type,key,option,&result)==1) &&
        frame_live(m,frame);
    m->busy=0;
    if (ok) *out=result;
    return ok;
}

static int await(void *opaque,uint32_t frame,const unsigned char *handle,uint32_t *out)
{
    CupDeviceTitleMusic3ds *m=opaque;
    if (!m || m->busy || !out || !handle || !frame_live(m,frame)) return 0;
    m->busy=1;
    int music=0;
    /* Ownership is an exact handle, not a Coroutine tag. Once owned,
     * a refused child never falls back to the other scheduler. */
    for (uint32_t i=0;i<CUP_TITLE_AUDIO_CLIP_LIMIT;++i)
        if (m->preload.entries[i].handle==handle) music=1;
    uint32_t ready=UINT32_MAX;
    const int ok=(music ? cup_title_music_preload_tick(&m->preload,frame) && frame_live(m,frame) &&
        cup_title_music_preload_await(&m->preload,frame,handle,&ready) :
        m->upstream_await(m->upstream_await_context,frame,handle,&ready)==1) &&
        ready<=1u && frame_live(m,frame);
    m->busy=0;
    if (ok) *out=ready;
    return ok;
}

int cup_device_title_music_3ds_mount(CupDeviceTitleMusic3ds *m,const CupOriginalDeviceBoot *boot,
    CupOriginalDeviceBootServices *v,uint32_t g,CupDeviceTitleMusicActivate activate,void *ctx,
    const CupTitleMusicPreloadEngine *engine)
{
    if (!m || m->owner || m->generation || m->preload.owner || !g || g!=cup_rt_generation() ||
        !boot || boot->owner || boot->attempted || boot->generation || !v || !activate || !engine ||
        engine->current_loader || !engine->dlc_enabled || !engine->create_coroutine) return 0;
    CupStartPreload *preload=&v->pipeline.preload;
    CupBootStartServices *flow=&v->pipeline.boot;
    if (!preload->dlc_load || !preload->load_asset || preload->preload_names ||
        preload->load_scene_async || preload->dlc_load==dlc || preload->load_asset==asset ||
        !v->preload_ready || v->preload_ready==preload_ready || !flow->await_engine ||
        flow->await_engine==await) return 0;
    m->owner=m;
    m->boot=boot;
    m->services=v;
    m->upstream=*preload;
    m->upstream_ready=v->preload_ready;
    m->upstream_await=flow->await_engine;
    m->upstream_await_context=flow->await_context;
    m->activate=activate;
    m->context=ctx;
    m->engine=*engine;
    m->engine.current_loader=cup_aot_boot_music_loader_current;
    m->generation=g;
    *preload=(CupStartPreload){m,dlc,0,asset,0};
    v->preload_ready=preload_ready;
    flow->await_engine=await;
    flow->await_context=m;
    return 1;
}

int cup_device_title_music_3ds_unmount(CupDeviceTitleMusic3ds *m)
{
    if (!m) return 0;
    if (!m->owner) return !m->boot && !m->services && !m->preload.owner;
    if (m->owner!=m || m->busy || m->preload.busy || m->generation!=cup_rt_generation() ||
        !m->boot || m->boot->input_scope_busy || m->boot->session.busy || m->boot->pipeline.flow.busy ||
        (m->preload.owner && (!m->preload.queue || m->preload.queue->busy)) || !m->services) return 0;
    CupOriginalDeviceBootServices *v=m->services;
    CupStartPreload *preload=&v->pipeline.preload;
    CupBootStartServices *flow=&v->pipeline.boot;
    if (preload->context!=m || preload->load_asset!=asset || preload->dlc_load!=dlc ||
        preload->preload_names || preload->load_scene_async || v->preload_ready!=preload_ready ||
        flow->await_engine!=await || flow->await_context!=m) return 0;
    *preload=m->upstream;
    v->preload_ready=m->upstream_ready;
    flow->await_engine=m->upstream_await;
    flow->await_context=m->upstream_await_context;
    /* Copied service cells in a retired boot still point to this owner,
     * so leave its borrow invalid and do not mutate the queue or arena. */
    *m=(CupDeviceTitleMusic3ds){0};
    return 1;
}
