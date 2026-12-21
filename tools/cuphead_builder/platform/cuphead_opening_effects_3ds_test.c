#include <assert.h>
#include "cuphead_opening_effects_3ds.h"
#include "cuphead_opening_targets_3ds.h"
#include "cuphead_opening_effect_targets_3ds.h"

const CupOpeningFxShaderIdentity cup_original_opening_shader_identity={0};
const CupOpeningBlurShaderIdentity cup_original_opening_blur_shader_identity={0};
static CupOpeningFxMaterialOwner grain,blur;
static CupOpeningCameraInstance cam;
static CupOpeningCameraInstanceServices clone;
static CupOpeningCameraLifecycle lifecycle;
static CupOpeningOffscreen3ds offscreen;
static CupOpeningSceneFrame scene;
static CupOpeningScanout3ds scanout;
static CupOpeningSubmitCpu cpu;
static CupOpeningCameraPass3ds pass;
static CupOpeningEffects3ds effects;
static CupOpeningChainOps ops;
static unsigned refuse,binds,checks,draws;
uint32_t cup_rt_generation(void) { return 5; }
int cup_opening_camera_lifecycle_activate(void *v,uint32_t g,const CupOpeningCameraComponents *c,
    unsigned char *const *a,uint32_t n,unsigned char *const *b,uint32_t m)
{ (void)v;(void)g;(void)c;(void)a;(void)n;(void)b;(void)m;assert(0);return 0; }
int cup_opening_camera_lifecycle_shader(void *v,uint32_t g,const uint8_t *key,unsigned char **out)
{ (void)v;(void)g;(void)key;(void)out;assert(0);return 0; }
int cup_opening_camera_instance_read(const CupOpeningCameraInstance *i,const CupBootRendererAwakeState *a,
    const CupBootRendererSetupLayout *layout,CupOpeningCameraComponents *out)
{ (void)i;(void)a;(void)layout;(void)out;assert(0);return 0; }
int cup_opening_effect_targets_3ds_matches(const CupOpeningChainOps *v,const CupOpeningCameraPass3ds *p,
    const CupOpeningCameraLifecycle *l)
{ assert(v==&ops && p==&pass && l==&lifecycle);return 1; }
int cup_opening_camera_pass_3ds_current(void *v,const CupOpeningSceneTargets *t)
{ return v==&pass && t==&scene.targets; }
int cup_opening_targets_3ds_output(void *v,const CupOpeningCpuTicket *t,const CupOpeningRasterSurface *r)
{ (void)v;(void)t;(void)r;assert(0);return 0; }
int cup_opening_targets_3ds_plain_destination(void *v,const CupOpeningSceneTargets *t,CupOpeningRasterSurface *r)
{ (void)v;(void)t;(void)r;assert(0);return 0; }
int cup_opening_scanout_3ds_stage_plain(CupOpeningScanout3ds *s,const CupOpeningSceneTargets *t,
    const CupOpeningRasterSurface *r)
{ (void)s;(void)t;(void)r;assert(0);return 0; }
int cup_opening_fx_material_owner_check(void *v,unsigned char *e,uint32_t *out)
{ (void)v;(void)e;(void)out;assert(0);return 0; }
int cup_opening_fx_material_owner_render(CupOpeningFxMaterialOwner *m,CupOpeningRenderResources *out)
{
    assert(m==&grain && !out->context && !out->check);
    ++checks;
    *out=(CupOpeningRenderResources){m,cup_opening_fx_material_owner_check};
    return 1;
}
int cup_opening_effect_chain_bind(CupOpeningEffectChain *s,const CupOpeningCameraLifecycle *l,
    const CupOpeningChainOps *v)
{
    assert(s==&effects.chain && l==&lifecycle && v->stage && v->stage_context==&effects);
    ++binds;
    if (refuse) return 0;
    s->lifecycle=l;
    return 1;
}
int cup_opening_effect_chain_draw(CupOpeningEffectChain *s,const CupOpeningSceneTargets *t)
{
    assert(s==&effects.chain && t==&scene.targets);
    ++draws;
    if (refuse) scene.draw.resources.context=&blur;
    return 1;
}

int main(void)
{
    grain=(CupOpeningFxMaterialOwner){.owner=&grain,.generation=5,.identity=&cup_original_opening_shader_identity};
    blur=(CupOpeningFxMaterialOwner){.owner=&blur,.generation=5,.blur_identity=&cup_original_opening_blur_shader_identity};
    lifecycle=(CupOpeningCameraLifecycle){.owner=&lifecycle,.instance=&cam,.material=&grain,.blur_material=&blur,.generation=5};
    clone=(CupOpeningCameraInstanceServices){.context=&lifecycle,.shader_context=&lifecycle,
        .shader=cup_opening_camera_lifecycle_shader,.activate=cup_opening_camera_lifecycle_activate};
    cam=(CupOpeningCameraInstance){.owner=&cam,.services=&clone,.generation=5};
    offscreen.camera=&cam;
    scanout.scene=&scene;
    cpu.admit_output=cup_opening_targets_3ds_output;
    cpu.output_context=&pass;
    pass=(CupOpeningCameraPass3ds){.owner=&pass,.offscreen=&offscreen,.scanout=&scanout,.cpu=&cpu};
    CupOpeningSceneFrameServices out={.context=&pass,.active=cup_opening_camera_pass_3ds_current,.cpu=&cpu};
    clone.shader_context=&grain;
    assert(!cup_original_opening_effects_3ds_bind(&effects,&pass,&lifecycle,&ops,&out) && !checks);
    clone.shader_context=&lifecycle;
    out.resources.context=&blur;
    assert(!cup_original_opening_effects_3ds_bind(&effects,&pass,&lifecycle,&ops,&out) && !checks);
    out.resources.context=NULL;
    refuse=1;
    assert(!cup_original_opening_effects_3ds_bind(&effects,&pass,&lifecycle,&ops,&out) &&
           !out.resources.context && !out.resources.check && !out.effects && !effects.owner);
    refuse=0;
    assert(cup_original_opening_effects_3ds_bind(&effects,&pass,&lifecycle,&ops,&out) &&
           out.resources.context==&grain && out.resources.check==cup_opening_fx_material_owner_check &&
           checks==2 && binds==2);
    scene.draw.resources=out.resources;
    assert(out.effects(out.effects_context,&scene.targets) && draws==1);
    refuse=1;
    assert(!out.effects(out.effects_context,&scene.targets) && draws==2);
    assert(!out.effects(out.effects_context,&scene.targets) && draws==2);
    return 0;
}
