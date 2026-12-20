#include "cuphead_opening_camera_lifecycle.h"
#include "cuphead_scene_membership.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_create.h"

static int component(uint32_t g,unsigned char *r,uint32_t tag,uint32_t *active,uint32_t *enabled)
{
    unsigned char *owner=0;
    if (!cup_u_read_component_gameobject(r,&owner)) return 0;
    unsigned char *tr=cup_u_get_transform(owner,CUP_NATIVE_TRANSFORM);
    return cup_u_scene_contains_live(g,r,tag,tr) &&
        cup_u_read_transform_owner_active_in_hierarchy(tr,CUP_NATIVE_TRANSFORM,active) &&
        cup_u_read_current_behaviour_enabled(r,enabled);
}

int cup_opening_camera_lifecycle_bind(CupOpeningCameraLifecycle *s,const CupOpeningCameraInstance *instance,
    CupOpeningFxMaterialOwner *m,CupOpeningCameraActivationOrder order,void *ctx)
{
    const uint32_t g=cup_rt_generation();
    if (!s || s->owner || !instance || instance->attempted || !m || m->owner!=m ||
        !g || m->generation!=g || !m->identity || m->busy || !order) return 0;
    *s=(CupOpeningCameraLifecycle){.owner=s,.instance=instance,.material=m,.order=order,
        .order_context=ctx,.generation=g};
    return 1;
}

static int same_key(const uint8_t *a,const uint8_t *b)
{
    for (unsigned i=0;i<32u;++i) if (a[i]!=b[i]) return 0;
    return 1;
}
int cup_opening_camera_lifecycle_bind_effects(CupOpeningCameraLifecycle *s,
    const CupOpeningCameraInstance *instance,CupOpeningFxMaterialOwner *grain,
    CupOpeningFxMaterialOwner *blur,CupOpeningCameraActivationOrder order,void *ctx)
{
    if (!grain || !grain->identity || !blur || blur==grain || blur->owner!=blur ||
        blur->generation!=cup_rt_generation() || blur->busy || !blur->blur_identity ||
        same_key(grain->identity->shader,blur->blur_identity->shader)) return 0;
    if (!cup_opening_camera_lifecycle_bind(s,instance,grain,order,ctx)) return 0;
    s->blur_material=blur;
    return 1;
}

int cup_opening_camera_lifecycle_shader(void *ctx,uint32_t g,const uint8_t *key,unsigned char **out)
{
    CupOpeningCameraLifecycle *s=ctx;
    if (!s || s->owner!=s || !s->blur_material || !key || !out || g!=s->generation || s->dispatching ||
        s->activated || s->failed || !s->instance->busy) return 0;
    if (same_key(key,s->material->identity->shader))
        return cup_opening_fx_material_owner_shader(s->material,g,key,out);
    if (same_key(key,s->blur_material->blur_identity->shader))
        return cup_opening_fx_material_owner_shader(s->blur_material,g,key,out);
    return 0;
}

static int world(const CupOpeningCameraLifecycle *s,uint32_t g,uint32_t e,uint32_t r)
{
    return g && g==s->generation && g==cup_rt_generation() && e &&
        e==cup_u_scene_membership_world_epoch(g) && r==cup_u_scene_membership_world_revision(g) && r;
}

int cup_opening_camera_lifecycle_activate(void *ctx,uint32_t g,const CupOpeningCameraComponents *c,
    unsigned char *const *owners,uint32_t n,unsigned char *const *comps,uint32_t count)
{
    CupOpeningCameraLifecycle *s=ctx;
    const uint32_t e=cup_u_scene_membership_world_epoch(g), r=cup_u_scene_membership_world_revision(g);
    if (!s || s->owner!=s || s->activated || s->dispatching || s->failed || !c || !world(s,g,e,r) ||
        s->instance->owner!=s->instance || !s->instance->busy || s->instance->epoch!=e) return 0;
    const CupOpeningCameraInstanceServices *v=s->instance->services;
    if (!v || v->context!=s || v->activate!=cup_opening_camera_lifecycle_activate ||
        owners!=v->owners || comps!=v->components || n!=v->owner_count || count!=v->component_count ||
        c->renderer_camera!=comps[v->plan->renderer_camera] || c->effect!=comps[v->plan->effect] ||
        c->camera!=comps[v->plan->camera]) return 0;
    unsigned char *blur=0;
    for (uint32_t i=0;i<count;++i) {
        const uint32_t tag=cup_rt_typeof(comps[i]);
        uint32_t behaviour;
        if (tag==CUP_OPENING_BLUR_GAMMA) {
            if (blur) return 0;
            blur=comps[i];
        } else if (comps[i]!=c->effect && comps[i]!=c->renderer_camera &&
                   cup_u_read_authored_behaviour_enabled(comps[i],&behaviour)) {
            return 0; /* This private scope proves exactly these scripts. */
        }
    }
    if (s->blur_material && !cup_opening_blur_material_owner_has_shader(s->blur_material,blur)) return 0;
    uint32_t wrap_active,wrap_enabled,effect_active,effect_enabled,blur_active,blur_enabled;
    if (!component(g,c->renderer_camera,CUP_BOOT_RENDERER_CAMERA,&wrap_active,&wrap_enabled) ||
        !component(g,c->effect,CUP_START_FX_COMPONENT,&effect_active,&effect_enabled) ||
        !component(g,blur,CUP_OPENING_BLUR_GAMMA,&blur_active,&blur_enabled)) return 0;
    const uint32_t required=(wrap_active ? 1u : 0u) | (effect_active && effect_enabled ? 2u : 0u) |
        (blur_active && blur_enabled ? 4u : 0u);
    CupOpeningCameraActivation p={0};
    s->dispatching=1;
    const int observed=s->order(s->order_context,c,owners,n,comps,count,&p);
    if (observed!=1 || !world(s,g,e,r) || p.generation!=g || p.epoch!=e || p.revision!=r || p.count>3)
        goto fail;
    uint32_t next_awake=0,next_wrap=0,next_effect=0,next_enabled=0,next_blur=0,next_blur_enabled=0;
    if (!component(g,c->renderer_camera,CUP_BOOT_RENDERER_CAMERA,&next_awake,&next_wrap) ||
        !component(g,c->effect,CUP_START_FX_COMPONENT,&next_effect,&next_enabled) ||
        !component(g,blur,CUP_OPENING_BLUR_GAMMA,&next_blur,&next_blur_enabled) ||
        next_blur!=blur_active || next_blur_enabled!=blur_enabled || next_awake!=wrap_active || next_wrap!=wrap_enabled || next_effect!=effect_active ||
        next_enabled!=effect_enabled) goto fail;
    uint32_t mask=0;
    for (unsigned i=0;i<p.count;++i) {
        const uint32_t item=p.events[i];
        if ((item!=1u && item!=2u && item!=4u) || (mask & item)) goto fail;
        mask|=item;
    }
    if (mask!=required) goto fail;
    for (unsigned i=0;i<p.count;++i) {
        uint32_t active=0,enabled=0;
        if (p.events[i]==CUP_OPENING_CAMERA_AWAKE) {
            if (!component(g,c->renderer_camera,CUP_BOOT_RENDERER_CAMERA,&active,&enabled) || !active ||
                !cup_u_set_monobehaviour_use_gui_layout(c->renderer_camera,0u)) goto fail;
        } else if (p.events[i]==CUP_OPENING_CAMERA_FX_ON_ENABLE) {
            if (!cup_start_fx_on_enable_original(c->effect)) goto fail;
        } else if (!cup_opening_blur_on_enable_original(blur)) goto fail;
        if (!world(s,g,e,r)) goto fail;
    }
    s->effect=c->effect;
    s->blur=blur;
    s->epoch=e;
    s->activated=1;
    s->dispatching=0;
    return 1;
fail:
    s->dispatching=0;
    s->failed=1;
    return 0;
}

int cup_opening_camera_lifecycle_start(CupOpeningCameraLifecycle *s,const CupBootRendererAwakeState *a,
    const CupBootRendererSetupLayout *l,uint32_t g,uint32_t e,uint32_t frame,unsigned char *effect)
{
    const uint32_t r=cup_u_scene_membership_world_revision(g);
    CupOpeningCameraComponents live;
    uint32_t active=0,enabled=0;
    if (!s || s->owner!=s || !s->activated || s->failed || s->dispatching || s->start_frame ||
        !frame || e!=s->epoch || !world(s,g,e,r) || effect!=s->effect ||
        !cup_opening_camera_instance_read(s->instance,a,l,&live) || live.effect!=effect ||
        !component(g,effect,CUP_START_FX_COMPONENT,&active,&enabled) || !active || !enabled)
        return 0;
    s->dispatching=1;
    s->start_frame=frame; /* mark before original capabilities can call back */
    const int ok=cup_opening_fx_material_owner_start(s->material,effect)==1 && world(s,g,e,r) &&
        cup_opening_camera_instance_read(s->instance,a,l,&live) && live.effect==effect;
    s->dispatching=0;
    if (!ok) s->failed=1;
    return ok;
}

int cup_opening_camera_lifecycle_blur_start(CupOpeningCameraLifecycle *s,const CupBootRendererAwakeState *a,
    const CupBootRendererSetupLayout *l,uint32_t g,uint32_t e,uint32_t frame,unsigned char *blur)
{
    const uint32_t r=cup_u_scene_membership_world_revision(g);
    CupOpeningCameraComponents live;
    uint32_t active=0,enabled=0;
    if (!s || s->owner!=s || !s->activated || s->failed || s->dispatching || s->blur_start_frame ||
        !frame || e!=s->epoch || !world(s,g,e,r) || !s->blur_material || blur!=s->blur ||
        !cup_opening_camera_instance_read(s->instance,a,l,&live) || live.effect!=s->effect ||
        !component(g,blur,CUP_OPENING_BLUR_GAMMA,&active,&enabled) || !active || !enabled) return 0;
    s->dispatching=1;
    s->blur_start_frame=frame;
    const int ok=cup_opening_blur_material_owner_start(s->blur_material,blur)==1 && world(s,g,e,r) &&
        cup_opening_camera_instance_read(s->instance,a,l,&live) && live.effect==s->effect &&
        component(g,blur,CUP_OPENING_BLUR_GAMMA,&active,&enabled) && active;
    s->dispatching=0;
    if (!ok) s->failed=1;
    return ok;
}
