#include "cuphead_opening_scene_frame.h"
#include "cuphead_object_arena.h"
#include "cuphead_boot_settings.h"
#include "cuphead_scene_membership.h"
#include "cuphead_unity_objects.h"

static int current(const CupOpeningSceneFrame *s,uint32_t g,uint32_t epoch,uint32_t frame) {
    return s && s->owner==s && !s->failed && g && g==s->generation && g==cup_rt_generation() &&
        epoch && epoch==cup_u_scene_membership_world_epoch(g) &&
        s->flow->owner==s->flow && !s->flow->busy && !s->flow->failed &&
        s->flow->generation==g && s->flow->frame==frame && s->flow->parent_frame==frame;
}

static int frame_current(const CupOpeningSceneFrame *s,uint32_t g,uint32_t epoch,uint32_t frame)
{
    return current(s,g,epoch,frame) && s->frame_revision &&
        s->frame_revision==cup_u_scene_membership_world_revision(g);
}

int cup_opening_scene_frame_receiver(const CupOpeningSceneFrame *s,unsigned char **out)
{
    if (!s || s->owner!=s || s->failed || s->generation!=cup_rt_generation() || !out ||
        s->flow->owner!=s->flow || s->flow->busy || s->flow->failed) return 0;
    unsigned char *effect=s->flow->grain.receiver;
    const CupOpeningSceneFrameServices *v=s->services;
    if (v->effects) {
        unsigned char *camera=0;
        if (v->camera_effect(v->effects_context,&camera)!=1 ||
            s->generation!=cup_rt_generation() || (effect && effect!=camera)) return 0;
        effect=camera;
    }
    unsigned char *go=0;
    if (effect && (cup_rt_typeof(effect)!=CUP_START_FX_COMPONENT ||
        !cup_u_read_component_gameobject(effect,&go) || !go)) return 0;
    if (s->flow->grain.receiver && (s->flow->grain.owner!=&s->flow->grain ||
        s->flow->grain.failed || s->flow->grain.generation!=s->generation)) return 0;
    *out=effect;
    return 1;
}

static int effect_live(const CupOpeningSceneFrame *s,const unsigned char *effect)
{
    unsigned char *live=0;
    return effect && cup_opening_scene_frame_receiver(s,&live) && live==effect;
}

static int render_active(void *context,uint32_t g,uint32_t epoch) {
    CupOpeningSceneFrame *s=context;
    const CupOpeningSceneTargets *t=&s->targets;
    return s->busy && t->generation==g && t->epoch==epoch && t->frame==s->last_frame &&
        frame_current(s,g,epoch,t->frame) && effect_live(s,t->effect) &&
        s->services->active(s->services->context,t)==1 &&
        frame_current(s,g,epoch,t->frame) && effect_live(s,t->effect);
}

static int render_cpu(void *context,uint32_t g,uint32_t epoch,unsigned char *src,
    unsigned char *dst,unsigned char *mat,uint32_t pass,const CupOpeningMaterial *data) {
    CupOpeningSceneFrame *s=context;
    CupOpeningSubmitCpu *cpu=s->services->cpu;
    return render_active(s,g,epoch) && src==s->targets.source && dst==s->targets.destination &&
        cpu->frame==s->targets.frame && cup_opening_submit_cpu(cpu,g,epoch,src,dst,mat,pass,data)==1 &&
        render_active(s,g,epoch);
}

static int render_plain(void *context,uint32_t g,uint32_t epoch,unsigned char *src,unsigned char *dst)
{
    CupOpeningSceneFrame *s=context;
    return render_active(s,g,epoch) && src==s->targets.source && dst==s->targets.destination &&
        s->services->plain(s->services->context,&s->targets)==1 && render_active(s,g,epoch);
}

static int render_extent(void *context,uint32_t g,uint32_t epoch,const unsigned char *src,
    uint32_t *width,uint32_t *height)
{
    CupOpeningSceneFrame *s=context;
    uint32_t w=0,h=0;
    if (!width || !height || width==height || src!=s->targets.source || !render_active(s,g,epoch) ||
        s->services->source_extent(s->services->context,&s->targets,&w,&h)!=1 ||
        !w || !h || !render_active(s,g,epoch)) return 0;
    *width=w;*height=h;
    return 1;
}

static int render_settings(void *context,uint32_t g,uint32_t epoch,unsigned char **out)
{
    CupOpeningSceneFrame *s=context;
    const CupStartTitleSource *v=&s->flow->services.settings;
    unsigned char *data=0;
    if (!out || !v->settings || !render_active(s,g,epoch) ||
        v->settings(v->context,&data)!=1 || !render_active(s,g,epoch) ||
        !cup_rt_matches_payload(data,CUP_BOOT_SETTINGS_TYPE,56u)) return 0;
    *out=data;
    return 1;
}

int cup_opening_scene_frame_bind(CupOpeningSceneFrame *s,CupBootStartFlow *flow,
                                 const CupOpeningSceneFrameServices *v) {
    const uint32_t g=cup_rt_generation();
    if (!s || s->owner || s->generation || s->busy || s->failed || !g ||
        !flow || flow->owner!=flow || flow->generation!=g || flow->failed ||
        !v || !v->compose || !v->active || !v->finish || !v->unity || !v->cpu ||
        (!!v->resources.check!=!!v->resources.context) || (!!v->effects!=!!v->effects_context) || (!!v->effects!=!!v->camera_effect) ||
        v->use_boot_settings>1u || (v->use_boot_settings && (!flow->services.settings.settings || !v->unity->settings_filter)) ||
        v->cpu->busy || !v->cpu->active || !v->cpu->capture || !v->cpu->publish) return 0;
    s->flow=flow;
    s->services=v;
    s->draw.resources=v->resources;
    s->generation=g;
    s->owner=s;
    return 1;
}

int cup_opening_scene_frame_draw(void *context,uint32_t g,uint32_t epoch,
                                 uint32_t frame,uint32_t scene) {
    CupOpeningSceneFrame *s=context;
    unsigned char *effect=0;
    if (scene || !current(s,g,epoch,frame) || s->busy || !frame || frame<=s->last_frame ||
        !cup_opening_scene_frame_receiver(s,&effect) || !effect || !current(s,g,epoch,frame) ||
        s->services->cpu->busy) return 0;
    const uint32_t revision=cup_u_scene_membership_world_revision(g);
    if (!revision) return 0;
    s->busy=1;
    s->last_frame=frame;
    s->frame_revision=revision;
    const CupOpeningSceneFrameServices *v=s->services;
    CupOpeningSceneTargets *t=&s->targets;
    t->generation=t->epoch=t->frame=0;
    t->effect=t->source=t->destination=0;
    const int composed=v->compose(v->context,g,epoch,frame,effect,t)==1;
    int ok=composed && t->frame==frame && t->effect==effect && t->source && t->destination &&
        t->source!=t->destination && render_active(s,g,epoch);
    if (ok) {
        v->cpu->frame=frame;
        if (v->effects)
            ok=v->effects(v->effects_context,t)==1 && render_active(s,g,epoch);
        else ok=cup_opening_render_draw_with_scene_services(&s->draw,v->unity,s,render_active,render_cpu,
                                                    v->plain ? render_plain : 0,
                                                    v->source_extent ? render_extent : 0,
                                                    v->use_boot_settings ? render_settings : 0,epoch,t->effect,t->source,t->destination)==1 &&
            render_active(s,g,epoch);
    }
    if (composed && v->finish(v->context,t,ok)!=1) ok=0;
    if (!ok || !frame_current(s,g,epoch,frame)) s->failed=1;
    s->frame_revision=0;
    s->busy=0;
    return !s->failed;
}
