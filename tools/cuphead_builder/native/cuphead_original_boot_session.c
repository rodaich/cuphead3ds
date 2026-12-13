#include "cuphead_original_boot_session.h"
#include "cuphead_first_awake.h"
#include "cuphead_object_arena.h"

static int live(const CupOriginalBootSession *s)
{
    return s && s->owner==s && !s->failed && s->generation &&
        s->generation==cup_rt_generation() && s->pipeline &&
        s->pipeline->owner==s->pipeline && s->pipeline->generation==s->generation;
}

static int preloading(const CupOriginalBootSession *s)
{
    return live(s) && s->preload_generation==s->generation && s->busy &&
        s->phase==CUP_ORIGINAL_BOOT_OPENING && s->pipeline->flow.busy &&
        s->pipeline->flow.parent.busy &&
        cup_u_scene_membership_world_epoch(s->generation)==s->boot_epoch;
}
static int load_dlc(void *opaque,unsigned char **out)
{
    CupOriginalBootSession *s=opaque;
    if (!out || !preloading(s) || s->preload_busy) return 0;
    unsigned char *value=0;
    s->preload_busy=1;
    const int ok=s->live_preloads.dlc_load(s->live_preloads.context,&value);
    s->preload_busy=0;
    if (ok!=1 || !preloading(s)) return 0;
    *out=value;
    return 1;
}
static int list_names(void *opaque,uint32_t type,const unsigned char *title,unsigned char **out)
{
    CupOriginalBootSession *s=opaque;
    if (!out || !preloading(s) || s->preload_busy) return 0;
    unsigned char *value=0;
    s->preload_busy=1;
    const int ok=s->live_preloads.preload_names(s->live_preloads.context,type,title,&value);
    s->preload_busy=0;
    if (ok!=1 || !preloading(s)) return 0;
    *out=value;
    return 1;
}
static int load_asset(void *opaque,uint32_t type,const unsigned char *key,unsigned char *option,unsigned char **out)
{
    CupOriginalBootSession *s=opaque;
    if (!out || !preloading(s) || s->preload_busy) return 0;
    unsigned char *value=0;
    s->preload_busy=1;
    const int ok=s->live_preloads.load_asset(s->live_preloads.context,type,key,option,&value);
    s->preload_busy=0;
    if (ok!=1 || !preloading(s)) return 0;
    *out=value;
    return 1;
}

int cup_original_boot_session_bind_preloads(CupOriginalBootSession *s,const CupStartPreload *source,
                                             CupStartPreload *out)
{
    const uint32_t g=cup_rt_generation();
    if (!s || s->owner || s->busy || s->failed || s->generation || s->preload_generation ||
        !source || !source->dlc_load || !source->preload_names || !source->load_asset ||
        source->load_scene_async || !out || source==out || out==&s->live_preloads || !g)
        return 0;
    s->live_preloads=*source;
    s->preload_generation=g;
    *out=(CupStartPreload){s,load_dlc,list_names,load_asset,cup_original_boot_session_request_title};
    return 1;
}

int cup_original_boot_session_open(CupOriginalBootSession *s,CupBootStartPipeline *p,
    const CupSceneForestContract *contract,const CupVerifiedSceneForestInstance *scene,uint32_t receiver_index,
    const CupTitleSceneBackend *loader,const CupOriginalBootFrameServices *frames)
{
    const uint32_t g=cup_rt_generation();
    if (!s || s->owner || s->busy || s->failed || s->generation || s->title.owner ||
        !p || p->owner!=p || !g || p->generation!=g || p->flow.owner!=&p->flow ||
        p->flow.generation!=g || p->flow.started || p->flow.frame ||
        (s->preload_generation && (s->preload_generation!=g || p->services.preload.dlc_load!=load_dlc ||
         p->services.preload.preload_names!=list_names || p->services.preload.load_asset!=load_asset)) ||
        p->services.preload.context!=s ||
        p->services.preload.load_scene_async!=cup_original_boot_session_request_title ||
        !contract || contract->build_index || !scene || scene->generation!=g ||
        scene->loader_handle || !loader || !loader->enqueue || !loader->activated ||
        !frames || !frames->awake || !frames->input || !frames->draw ||
        cup_u_scene_membership_world_epoch(g)) return 0;
    s->busy=1;
    if (!cup_scene_boot_publish_forest(contract,scene,receiver_index,&s->receiver)) {
        s->busy=0;
        return 0;
    }
    s->boot_epoch=cup_u_scene_membership_world_epoch(g);
    s->generation=g;
    s->pipeline=p;
    s->frames=*frames;
    s->owner=s;
    uint32_t rate=0;
    if (!s->boot_epoch || !cup_title_scene_request_bind(&s->title,g,&p->flow,loader) ||
        frames->awake(s->receiver)!=1 || !live(s) ||
        cup_u_scene_membership_world_epoch(g)!=s->boot_epoch ||
        !cup_u_first_awake_read_frame_rate(&rate) || rate!=60u) {
        s->busy=0;
        s->failed=1;
        return 0;
    }
    s->phase=CUP_ORIGINAL_BOOT_OPENING;
    s->busy=0;
    return 1;
}

int cup_original_boot_session_request_title(void *opaque,uint32_t index,uint32_t mode,unsigned char **out)
{
    CupOriginalBootSession *s=opaque;
    if (!live(s) || !s->busy || s->preload_busy || s->phase!=CUP_ORIGINAL_BOOT_OPENING ||
        cup_u_scene_membership_world_epoch(s->generation)!=s->boot_epoch ||
        !cup_title_scene_request_start(&s->title,index,mode,out)) return 0;
    s->phase=CUP_ORIGINAL_BOOT_LOADING;
    return 1;
}

int cup_original_boot_session_publish_title(CupOriginalBootSession *s,
    const CupSceneForestContract *contract,const CupVerifiedSceneForestInstance *instance)
{
    if (!live(s) || s->busy || s->phase!=CUP_ORIGINAL_BOOT_LOADING) return 0;
    s->busy=1;
    const int ok=cup_title_scene_request_publish(&s->title,contract,instance);
    s->busy=0;
    return ok && live(s);
}

int cup_original_boot_session_activate_title(CupOriginalBootSession *s,uint32_t ticket)
{
    if (!live(s) || s->busy || s->phase!=CUP_ORIGINAL_BOOT_LOADING) return 0;
    s->busy=1;
    const int ok=cup_title_scene_request_finish(&s->title,ticket);
    s->busy=0;
    if (!ok || !live(s) || !cup_title_scene_request_is_active(&s->title)) return 0;
    s->phase=CUP_ORIGINAL_BOOT_TITLE;
    return 1;
}

int cup_original_boot_session_step(CupOriginalBootSession *s,const Cup3dsHidSample *input)
{
    if (!live(s) || s->busy || !input || input->generation!=s->generation ||
        !input->frame || input->frame<=s->frame) return 0;
    const uint32_t g=s->generation, epoch=cup_u_scene_membership_world_epoch(g);
    if ((s->phase==CUP_ORIGINAL_BOOT_OPENING && epoch!=s->boot_epoch) ||
        (s->phase==CUP_ORIGINAL_BOOT_TITLE && !cup_title_scene_request_is_active(&s->title))) return 0;
    s->busy=1;
    s->frame=input->frame;
    int ok=s->frames.input(s->frames.context,input)==1 && live(s) &&
        cup_u_scene_membership_world_epoch(g)==epoch;
    if (ok && s->phase==CUP_ORIGINAL_BOOT_OPENING) {
        CupBootStartFlow *flow=&s->pipeline->flow;
        CupFirstStartStep step=CUP_FIRST_START_FAIL;
        if (cup_boot_start_flow_begin_frame(flow,s->frame))
            step=flow->started?cup_boot_start_flow_resume(flow):cup_boot_start_flow_start(flow,s->receiver);
        if (step==CUP_FIRST_START_WAIT || step==CUP_FIRST_START_HANDOFF)
            ok=s->phase==CUP_ORIGINAL_BOOT_OPENING && cup_boot_start_flow_tick_effect(flow);
        else
            ok=step==CUP_FIRST_START_DONE && s->phase==CUP_ORIGINAL_BOOT_LOADING && s->title.operation;
    }
    if (ok && s->phase!=CUP_ORIGINAL_BOOT_LOADING) {
        const uint32_t scene=s->phase==CUP_ORIGINAL_BOOT_TITLE?1u:0u;
        ok=s->frames.draw(s->frames.context,g,epoch,s->frame,scene)==1;
    }
    if (!ok || !live(s) || cup_u_scene_membership_world_epoch(g)!=epoch) s->failed=1;
    s->busy=0;
    return !s->failed;
}
