#include "cuphead_boot_start_pipeline.h"
#include "cuphead_object_arena.h"

static int live(const CupBootStartPipeline *p)
{
    return p && p->owner==p && p->flow.busy && p->generation && p->generation==cup_rt_generation();
}
static int counter(void *ctx,uint32_t *value)
{
    CupBootStartPipeline *p=ctx;
    return live(p) && p->services.load_counter(p->services.context,value)==1 && live(p);
}
static int assets(void *ctx,uint32_t owner,uint32_t *value)
{
    CupBootStartPipeline *p=ctx;
    return live(p) && p->services.persistent_loaded(p->services.context,owner,value)==1 && live(p);
}
static int refresh(void *ctx)
{
    CupBootStartPipeline *p=ctx;
    return live(p) && p->services.refresh_dlc(p->services.context)==1 && live(p);
}
static int full(void *ctx)
{
    CupBootStartPipeline *p=ctx;
    return live(p) && p->methods.init_full(&p->services.full)==1 && live(p);
}
static int preload(void *ctx,unsigned char *it,uint32_t *more,unsigned char **current)
{
    CupBootStartPipeline *p=ctx;
    return live(p) && p->methods.preload(&p->services.preload,it,more,current)==1 && live(p);
}
static int loaded(void *ctx,unsigned char *it,uint32_t *more,unsigned char **current)
{
    CupBootStartPipeline *p=ctx;
    return live(p) && p->methods.loaded(&p->loaded,it,more,current)==1 && live(p);
}

int cup_boot_start_pipeline_bind(CupBootStartPipeline *p,uint32_t g,
                                 const CupBootStartPipelineMethods *m,const CupBootStartPipelineServices *s)
{
    if (!p || p->owner || p->generation || !g || g!=cup_rt_generation() || !m || !s ||
        !m->loaded || !m->preload || !m->init_full || s->boot.later.move || s->boot.later.context ||
        !s->load_counter || !s->persistent_loaded || !s->refresh_dlc ||
        !s->full.instantiate_prefab || !s->full.activate || !s->full.player_awake ||
        !s->full.online_get || !s->full.online_init || !s->full.plm_get || !s->full.plm_init ||
        !s->full.player_init || !s->preload.dlc_load || !s->preload.preload_names ||
        !s->preload.load_asset || !s->preload.load_scene_async) return 0;
    CupBootStartServices boot=s->boot;
    boot.later=(CupFirstStartContinuation){loaded,p};
    if (!cup_boot_start_flow_bind(&p->flow,g,&m->entry,&boot)) return 0;
    p->methods=*m;
    p->services=*s;
    p->loaded=(CupStartLoaded){p,counter,assets,full,refresh,{preload,p}};
    p->generation=g;
    p->owner=p;
    return 1;
}
