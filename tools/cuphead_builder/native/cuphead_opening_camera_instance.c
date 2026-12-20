#include "cuphead_opening_camera_instance.h"
#include "cuphead_arena_fresh_internal.h"
#include "cuphead_first_start_fx.h"
#include "cuphead_object_arena.h"
#include "cuphead_scene_membership.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

static int current(const CupOpeningCameraInstance *s)
{
    return s && s->owner==s && !s->failed && s->generation==cup_rt_generation() &&
        s->epoch && s->epoch==cup_u_scene_membership_world_epoch(s->generation);
}

int cup_opening_camera_instance_bind(CupOpeningCameraInstance *s,const CupOpeningCameraInstanceServices *v)
{
    const uint32_t g=cup_rt_generation();
    if (!s || s->owner || s->attempted || s->busy || s->failed || !g || !v ||
        !v->plan || !v->excluded || !v->owners || !v->components || v->owners==v->components ||
        !v->prepare || !v->shader || !v->activate ||
        cup_rt_typeof(v->prefab_asset)!=CUP_BOOT_RENDERER_CAMERA ||
        cup_u_is_registered_component(v->prefab_asset,CUP_BOOT_RENDERER_CAMERA)) return 0;
    const CupOpeningCameraForestPlan *p=v->plan;
    if (!p->owner_count || p->owner_count>CUP_ARENA_FRESH_LIMIT/2u || p->component_count<p->owner_count ||
        p->component_count>CUP_ARENA_FRESH_LIMIT-p->owner_count ||
        v->owner_count!=p->owner_count || v->component_count!=p->component_count ||
        v->exclusion_count!=p->component_count ||
        p->renderer_camera>=p->component_count || p->camera>=p->component_count || p->effect>=p->component_count)
        return 0;
    for (uint32_t i=0;i<p->component_count;++i) if (v->excluded[i]>1u) return 0;
    s->services=v;
    s->generation=g;
    s->owner=s;
    return 1;
}

static int exact(const CupOpeningCameraInstanceServices *v,const CupOpeningCameraComponents *x)
{
    const CupOpeningCameraForestPlan *p=v->plan;
    return x->renderer_camera && x->renderer_camera!=v->prefab_asset &&
        x->renderer_camera==v->components[p->renderer_camera] &&
        cup_u_is_registered_component(x->renderer_camera,CUP_BOOT_RENDERER_CAMERA) &&
        x->camera==v->components[p->camera] && cup_u_is_registered_component(x->camera,CUP_NATIVE_CAMERA) &&
        x->effect==v->components[p->effect] && cup_u_is_registered_component(x->effect,CUP_START_FX_COMPONENT);
}

static int admit(const CupOpeningCameraInstanceServices *v,uint32_t g,uint32_t checkpoint)
{
    CupSceneMembershipComponent rows[v->component_count];
    if (!cup_u_match_registered_forest(g,v->owners,v->owner_count,v->components,v->component_count)) return 0;
    unsigned char *root=cup_u_get_transform(v->owners[0],CUP_NATIVE_TRANSFORM);
    if (!root) return 0;
    for (uint32_t i=0;i<v->owner_count;++i)
        if (!cup_rt_payload_allocated_after(v->owners[i],CUP_NATIVE_GAMEOBJECT,g,checkpoint)) return 0;
    for (uint32_t i=0;i<v->component_count;++i) {
        unsigned char *p=v->components[i],*owner=0;
        const uint32_t tag=cup_rt_typeof(p);
        if (!tag || !cup_rt_payload_allocated_after(p,tag,g,checkpoint) ||
            !cup_u_read_component_gameobject(p,&owner)) return 0;
        uint32_t j=0;
        while (j<v->owner_count && owner!=v->owners[j]) ++j;
        if (j==v->owner_count) return 0;
        const unsigned char *node=cup_u_get_transform(owner,CUP_NATIVE_TRANSFORM);
        if (!node) return 0;
        rows[i]=(CupSceneMembershipComponent){p,node,v->excluded[i]};
    }
    return cup_u_scene_membership_admit(g,root,rows,v->component_count);
}

int cup_opening_camera_instantiate(void *opaque,unsigned char *asset,unsigned char **out)
{
    CupOpeningCameraInstance *s=opaque;
    if (!s || s->owner!=s || s->attempted || s->busy || s->generation!=cup_rt_generation() ||
        asset!=s->services->prefab_asset || !out || !cup_u_scene_membership_world_epoch(s->generation)) return 0;
    const CupOpeningCameraInstanceServices *v=s->services;
    const uint32_t g=s->generation,checkpoint=cup_rt_allocation_checkpoint();
    s->epoch=cup_u_scene_membership_world_epoch(g);
    s->attempted=s->busy=1;
    CupOpeningCameraComponents x;
    x.renderer_camera=x.camera=x.effect=0;
    const int ok=v->prepare(g,v->owners,v->owner_count,v->components,v->component_count,&x,v->shader,v->shader_context ? v->shader_context : v->context)==1 &&
        current(s) && exact(v,&x) && admit(v,g,checkpoint) &&
        v->activate(v->context,g,&x,v->owners,v->owner_count,v->components,v->component_count)==1 &&
        current(s) && exact(v,&x);
    s->busy=0;
    if (!ok) { s->failed=1; return 0; }
    s->ready.renderer_camera=x.renderer_camera;
    s->ready.camera=x.camera;
    s->ready.effect=x.effect;
    *out=x.renderer_camera;
    return 1;
}

static int scene_live(uint32_t g,unsigned char *p,uint32_t tag)
{
    unsigned char *owner=0;
    if (!cup_u_read_component_gameobject(p,&owner)) return 0;
    return cup_u_scene_contains_live(g,p,tag,cup_u_get_transform(owner,CUP_NATIVE_TRANSFORM));
}

int cup_opening_camera_instance_read(const CupOpeningCameraInstance *s,const CupBootRendererAwakeState *a,
    const CupBootRendererSetupLayout *layout,CupOpeningCameraComponents *out)
{
    unsigned char *renderer_camera=0;
    if (!out || !current(s) || s->busy || !exact(s->services,&s->ready) ||
        !cup_boot_renderer_live_camera(a,layout,&renderer_camera) ||
        renderer_camera!=s->ready.renderer_camera ||
        !scene_live(s->generation,renderer_camera,CUP_BOOT_RENDERER_CAMERA) ||
        !scene_live(s->generation,s->ready.camera,CUP_NATIVE_CAMERA) ||
        !scene_live(s->generation,s->ready.effect,CUP_START_FX_COMPONENT)) return 0;
    *out=s->ready;
    return 1;
}

int cup_opening_camera_instance_authored_render(const CupOpeningCameraInstance *s,
    const CupBootRendererAwakeState *a,const CupBootRendererSetupLayout *l,
    const unsigned char *camera,const CupOpeningCameraRenderAuthored **out)
{
    CupOpeningCameraComponents bound;
    if (!out || !camera || !cup_opening_camera_instance_read(s,a,l,&bound) ||
        camera!=bound.camera) return 0;
    const CupOpeningCameraRenderAuthored *render=&s->services->plan->render;
    if (!render->clear_flags || render->clear_flags>4u || render->target_display>0x7fffffffu ||
        render->target_file>0x7fffffffu ||
        (render->target_file && !(render->target_path_low|render->target_path_high))) return 0;
    for (uint32_t i=0;i<4u;++i)
        if ((render->background[i]&0x7f800000u)==0x7f800000u ||
            (render->viewport[i]&0x7f800000u)==0x7f800000u) return 0;
    *out=render;
    return 1;
}
