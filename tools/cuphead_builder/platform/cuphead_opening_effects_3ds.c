#include "cuphead_opening_effects_3ds.h"
#include "cuphead_opening_effect_targets_3ds.h"
#include "cuphead_opening_targets_3ds.h"
#include "cuphead_object_arena.h"

static int receiver(void *opaque,unsigned char **out)
{
    CupOpeningEffects3ds *s=opaque;
    if (!s || s->owner!=s || !out) return 0;
    const CupOpeningCameraLifecycle *l=s->chain.lifecycle;
    const CupOpeningOffscreen3ds *o=s->pass->offscreen;
    if (!l || l->owner!=l || l->generation!=cup_rt_generation() || l->instance!=o->camera ||
        l->failed || l->dispatching || o->camera->failed) return 0;
    if (!l->activated) {
        if (o->camera->attempted) return 0;
        *out=0;
        return 1;
    }
    CupOpeningCameraComponents live;
    if (!cup_opening_camera_instance_read(o->camera,o->awake,o->layout,&live) || live.effect!=l->effect)
        return 0;
    *out=live.effect;
    return 1;
}
static int effect_frame(void *opaque,const CupOpeningSceneTargets *t)
{
    CupOpeningEffects3ds *s=opaque;
    if (!s || s->owner!=s || !cup_opening_camera_pass_3ds_current(s->pass,t)) return 0;
    const CupOpeningRenderResources *r=&s->pass->scanout->scene->draw.resources;
    return r->context==s->chain.lifecycle->material && r->check==cup_opening_fx_material_owner_check &&
        cup_opening_effect_chain_draw(&s->chain,t) &&
        r->context==s->chain.lifecycle->material && r->check==cup_opening_fx_material_owner_check &&
        cup_opening_camera_pass_3ds_current(s->pass,t);
}
static int stage(void *opaque,const CupOpeningSceneTargets *t,const CupOpeningRasterSurface *result)
{
    CupOpeningEffects3ds *s=opaque;
    CupOpeningRasterSurface destination={0};
    if (!s || s->owner!=s || !s->chain.busy || !result || !t ||
        !cup_opening_camera_pass_3ds_current(s->pass,t) || s->pass->cpu->busy || s->pass->cpu->current ||
        s->pass->scanout->staged.frame || s->pass->cpu->admit_output!=cup_opening_targets_3ds_output ||
        !cup_opening_targets_3ds_plain_destination(s->pass->cpu->output_context,t,&destination) ||
        !destination.rgba || result->rgba!=destination.rgba || result->width!=destination.width ||
        result->height!=destination.height || result->stride!=destination.stride ||
        result->bytes!=destination.bytes || !cup_opening_camera_pass_3ds_current(s->pass,t)) return 0;
    return cup_opening_scanout_3ds_stage_plain(s->pass->scanout,t,result);
}
/* The generated split camera clone, Start dispatcher and per-frame
 * CheckResources must all use the same arena-local Grain/Blur owners. */
static int same_clone_materials(const CupOpeningCameraLifecycle *l,const CupOpeningCameraInstance *i)
{
    const uint32_t g=cup_rt_generation();
    if (!g || !l || l->owner!=l || l->generation!=g || l->dispatching || l->activated ||
        l->failed || l->instance!=i || !i || i->owner!=i || i->generation!=g ||
        i->busy || i->attempted || i->failed) return 0;
    const CupOpeningCameraInstanceServices *v=i->services;
    const CupOpeningFxMaterialOwner *grain=l->material,*blur=l->blur_material;
    return v && v->context==l && v->activate==cup_opening_camera_lifecycle_activate &&
        v->shader_context==l && v->shader==cup_opening_camera_lifecycle_shader &&
        grain && grain->owner==grain && grain->generation==g && !grain->busy &&
        grain->identity==&cup_original_opening_shader_identity &&
        blur && blur!=grain && blur->owner==blur && blur->generation==g && !blur->busy &&
        blur->blur_identity==&cup_original_opening_blur_shader_identity;
}

int cup_original_opening_effects_3ds_bind(CupOpeningEffects3ds *s,CupOpeningCameraPass3ds *p,
    const CupOpeningCameraLifecycle *l,const CupOpeningChainOps *v,CupOpeningSceneFrameServices *out)
{
    if (!s || s->owner || !p || p->owner!=p || p->busy || p->targets.frame || !p->scanout ||
        !p->offscreen || !p->cpu || p->cpu->busy || p->cpu->current ||
        p->cpu->admit_output!=cup_opening_targets_3ds_output || !p->cpu->output_context ||
        !p->scanout->scene || p->scanout->scene->owner || p->scanout->staged.frame ||
        !same_clone_materials(l,p->offscreen->camera) || !v || v->stage || v->stage_context ||
        !out || out->context!=p || out->active!=cup_opening_camera_pass_3ds_current ||
        out->cpu!=p->cpu || out->effects || out->effects_context || out->camera_effect ||
        out->resources.context || out->resources.check) return 0;
    CupOpeningRenderResources resources={0};
    if (!cup_opening_effect_targets_3ds_matches(v,p,l) ||
        !cup_opening_fx_material_owner_render(l->material,&resources)) return 0;
    CupOpeningChainOps actual=*v;
    actual.stage=stage;
    actual.stage_context=s;
    if (!cup_opening_effect_chain_bind(&s->chain,l,&actual)) return 0;
    s->pass=p;
    s->owner=s;
    out->resources=resources;
    out->effects=effect_frame;
    out->effects_context=s;
    out->camera_effect=receiver;
    return 1;
}
