#include "cuphead_opening_fx_material_owner.h"
#include "cuphead_object_arena.h"
#include "cuphead_arena_fresh_internal.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_renderer_material.h"

enum { MATERIAL_BYTES=8,FLAGS=4,EFFECT_BYTES=96,EFFECT_SHADER=4 };

static int valid(const CupOpeningFxMaterialOwner *s)
{
    return s && s->owner==s && !!s->identity!=!!s->blur_identity &&
        s->generation && !s->busy && s->generation==cup_rt_generation();
}
static int key_matches(const uint8_t *a,const uint8_t *b)
{
    uint8_t any=0;
    if (!a || !b) return 0;
    for (unsigned i=0;i<32;++i) {
        if (a[i]!=b[i]) return 0;
        any|=a[i];
    }
    return any!=0;
}
static const uint8_t *shader_key(const CupOpeningFxMaterialOwner *s)
{
    return s->blur_identity ? s->blur_identity->shader : s->identity->shader;
}
static int shader_known(const CupOpeningFxMaterialOwner *s,const unsigned char *shader)
{
    return shader && s->shader==shader &&
        cup_rt_matches_payload(shader,CUP_U_OPENING_SHADER_ASSET,32) &&
        cup_u_is_known_object(shader,CUP_U_OPENING_SHADER_ASSET) &&
        key_matches(shader,shader_key(s));
}
static uint32_t word(const unsigned char *p)
{
    return (uint32_t)p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);
}
static int material_known(const CupOpeningFxMaterialOwner *s,const unsigned char *m)
{
    return cup_rt_matches_payload(m,CUP_U_MATERIAL_INSTANCE,MATERIAL_BYTES) &&
           cup_u_is_known_object(m,CUP_U_MATERIAL_INSTANCE) &&
           shader_known(s,(const unsigned char *)(uintptr_t)word(m));
}

typedef struct {
    const uint8_t *key;
    unsigned char *shader,*result;
    uint32_t tag;
} Publish;
static int publish_object(unsigned char *const *fresh,uint32_t count,void *ctx)
{
    Publish *p=ctx;
    if (count!=1u) return 0;
    unsigned char *obj=fresh[0];
    if (p->key) {
        for (unsigned i=0;i<32;++i) obj[i]=p->key[i];
    } else if (!cup_rt_store_ref(obj,p->shader,CUP_U_OPENING_SHADER_ASSET)) return 0;
    if (cup_rt_typeof(obj)!=p->tag || !cup_u_register(obj,obj)) return 0;
    p->result=obj;
    return 1;
}
int cup_opening_fx_material_owner_shader(void *ctx,uint32_t g,const uint8_t *key,unsigned char **out)
{
    CupOpeningFxMaterialOwner *s=ctx;
    if (!valid(s) || s->generation!=g || !out || !key_matches(key,shader_key(s))) return 0;
    if (!s->shader) {
        const CupArenaFreshSpec spec={CUP_U_OPENING_SHADER_ASSET,32u};
        Publish p={key,0,0,CUP_U_OPENING_SHADER_ASSET};
        if (!cup_rt_publish_fresh_batch(g,&spec,1u,publish_object,&p)) return 0;
        s->shader=p.result;
    }
    if (!shader_known(s,s->shader) || cup_u_equal(s->shader,0)) return 0;
    *out=s->shader;
    return 1;
}

static int shader_truth(void *ctx,const unsigned char *shader,uint32_t *out)
{
    CupOpeningFxMaterialOwner *s=ctx;
    if (!valid(s) || !out || (shader && !shader_known(s,shader))) return 0;
    *out=shader && !cup_u_equal((unsigned char *)shader,0);
    return 1;
}
static int shader_equal(void *ctx,const unsigned char *a,const unsigned char *b,uint32_t *out)
{
    CupOpeningFxMaterialOwner *s=ctx;
    if (!valid(s) || !out || (a && !shader_known(s,a)) || (b && !shader_known(s,b))) return 0;
    *out=cup_u_equal((unsigned char *)a,(unsigned char *)b);
    return 1;
}
static int shader_supported(void *ctx,const unsigned char *shader,uint32_t *out)
{
    CupOpeningFxMaterialOwner *s=ctx;
    uint32_t availability=2;
    if (!valid(s) || !out || !shader_known(s,shader) || cup_u_equal((unsigned char *)shader,0)) return 0;
    s->busy=1;
    const int ok=s->blur_identity ?
        s->blur_availability(s->backend.context,s->generation,s->blur_identity,&availability) :
        s->backend.availability(s->backend.context,s->generation,s->identity,&availability);
    s->busy=0;
    if (!valid(s) || ok!=1 || availability>1u) return 0;
    *out=availability;
    return 1;
}
static int material_truth(void *ctx,const unsigned char *material,uint32_t *out)
{
    CupOpeningFxMaterialOwner *s=ctx;
    if (!valid(s) || !out || (material && !material_known(s,material))) return 0;
    *out=material && !cup_u_equal((unsigned char *)material,0);
    return 1;
}
static int material_shader(void *ctx,const unsigned char *material,unsigned char **out)
{
    CupOpeningFxMaterialOwner *s=ctx;
    uint32_t live;
    if (!out || !material_truth(ctx,material,&live) || !live) return 0;
    *out=s->shader;
    return 1;
}
static int material_create(void *ctx,const unsigned char *shader,unsigned char **out)
{
    CupOpeningFxMaterialOwner *s=ctx;
    if (!valid(s) || !out || !shader_known(s,shader) || cup_u_equal((unsigned char *)shader,0)) return 0;
    const CupArenaFreshSpec spec={CUP_U_MATERIAL_INSTANCE,MATERIAL_BYTES};
    Publish p={0,s->shader,0,CUP_U_MATERIAL_INSTANCE};
    if (!cup_rt_publish_fresh_batch(s->generation,&spec,1u,publish_object,&p)) return 0;
    *out=p.result;
    return 1;
}
static int material_hide_flags(void *ctx,unsigned char *material,uint32_t flags)
{
    uint32_t live;
    if (flags!=52u || !material_truth(ctx,material,&live) || !live) return 0;
    for (unsigned i=0;i<4;++i) material[FLAGS+i]=(unsigned char)(flags>>(8u*i));
    return 1;
}
int cup_opening_fx_material_owner_flags(const CupOpeningFxMaterialOwner *s,const unsigned char *m,uint32_t *out)
{
    if (!valid(s) || !out || !material_known(s,m) || cup_u_equal((unsigned char *)m,0)) return 0;
    *out=word(m+FLAGS);
    return 1;
}
static int destroy_material(void *ctx,unsigned char *material)
{
    uint32_t live;
    return material_truth(ctx,material,&live) && live && cup_u_finalize_destroy(material);
}
#define BOOL_BRIDGE(name) \
static int name(void *ctx,uint32_t *out) { \
    CupOpeningFxMaterialOwner *s=ctx; \
    uint32_t value=2; \
    if (!valid(s) || !out) return 0; \
    s->busy=1; const int ok=s->backend.name(s->backend.context,&value); s->busy=0; \
    if (!valid(s) || ok!=1 || value>1u) return 0; \
    *out=value; return 1; \
}
BOOL_BRIDGE(supports_image_effects)
BOOL_BRIDGE(supports_compute_shaders)
#undef BOOL_BRIDGE

static int format(void *ctx,uint32_t f,uint32_t *out)
{
    CupOpeningFxMaterialOwner *s=ctx;
    uint32_t value=2;
    if (!valid(s) || !out || f!=2u) return 0;
    s->busy=1; const int ok=s->backend.supports_render_texture_format(s->backend.context,f,&value); s->busy=0;
    if (!valid(s) || ok!=1 || value>1u) return 0;
    *out=value;
    return 1;
}
static int graphics(void *ctx,int32_t *out)
{
    CupOpeningFxMaterialOwner *s=ctx;
    int32_t value=0;
    if (!valid(s) || !out) return 0;
    s->busy=1; const int ok=s->backend.graphics_shader_level(s->backend.context,&value); s->busy=0;
    if (!valid(s) || ok!=1) return 0;
    *out=value;
    return 1;
}
static int start_animation(void *ctx,unsigned char *effect,unsigned char *iterator)
{
    CupOpeningFxMaterialOwner *s=ctx;
    if (!valid(s)) return 0;
    /* Original StartCoroutine can synchronously invoke MoveNext. Avoid setting
       busy across dispatch: its ordinary render/material reads are legitimate. */
    return s->backend.start_animation(s->backend.context,effect,iterator)==1 && valid(s);
}
int cup_opening_fx_material_owner_bind(CupOpeningFxMaterialOwner *s,uint32_t g,
    const CupOpeningFxShaderIdentity *proof,const CupOpeningGrainSource *grain,
    const CupOpeningFragmentPass vertices[3],const CupOpeningFragmentPass fragments[3],
    const CupOpeningFxMaterialBackend *backend)
{
    if (!s || s->owner || !g || g!=cup_rt_generation() || !proof || !grain ||
        grain->shader_slot!=EFFECT_SHADER || !vertices || !fragments || !key_matches(proof->shader,grain->shader_key) ||
        !backend || !backend->supports_render_texture_format || !backend->graphics_shader_level ||
        !backend->supports_compute_shaders || !backend->supports_image_effects ||
        !backend->availability || !backend->start_animation) return 0;
    for (unsigned i=0;i<3;++i)
        if (!vertices[i].eval || !fragments[i].eval ||
            !key_matches(vertices[i].source_sha256,proof->vertices[i]) ||
            !key_matches(fragments[i].source_sha256,proof->fragments[i])) return 0;
    s->owner=s;
    s->generation=g;
    s->shader=0;
    s->busy=0;
    s->identity=proof;
    s->blur_identity=0;
    s->blur_availability=0;
    s->backend=*backend;
    s->lifecycle=(CupStartFxInitialize){s,supports_image_effects,material_truth,destroy_material,start_animation};
    s->resources=(CupStartFxResources){s,&s->lifecycle,format,graphics,supports_compute_shaders,
         shader_truth,shader_supported,material_shader,shader_equal,material_create,material_hide_flags};
    return 1;
}

int cup_opening_blur_material_owner_bind(CupOpeningFxMaterialOwner *s,uint32_t g,
    const CupOpeningBlurShaderIdentity *proof,const CupOpeningBlurSource *source,
    const CupOpeningFragmentPass vertices[4],const CupOpeningFragmentPass fragments[4],
    const CupOpeningBlurMaterialBackend *backend)
{
    if (!s || s->owner || !g || g!=cup_rt_generation() || !proof || !source ||
        !vertices || !fragments || !key_matches(proof->shader,source->shader_key) ||
        !backend || !backend->supports_render_texture_format || !backend->graphics_shader_level ||
        !backend->supports_compute_shaders || !backend->supports_image_effects || !backend->availability)
        return 0;
    for (unsigned i=0;i<CUP_OPENING_BLUR_PASS_COUNT;++i)
        if (!vertices[i].eval || !fragments[i].eval ||
            !key_matches(vertices[i].source_sha256,proof->vertices[i]) ||
            !key_matches(fragments[i].source_sha256,proof->fragments[i])) return 0;
    s->owner=s;
    s->generation=g;
    s->identity=0;
    s->shader=0;
    s->busy=0;
    s->blur_identity=proof;
    s->blur_availability=backend->availability;
    s->backend=(CupOpeningFxMaterialBackend){backend->context,backend->supports_render_texture_format,
        backend->graphics_shader_level,backend->supports_compute_shaders,backend->supports_image_effects,0,0};
    /* Inherited Start for BlurGamma only runs its virtual CheckResources. */
    s->lifecycle=(CupStartFxInitialize){s,supports_image_effects,material_truth,destroy_material,0};
    s->resources=(CupStartFxResources){s,&s->lifecycle,format,graphics,supports_compute_shaders,
         shader_truth,shader_supported,material_shader,shader_equal,material_create,material_hide_flags};
    return 1;
}

int cup_opening_blur_material_owner_has_shader(const CupOpeningFxMaterialOwner *s,const unsigned char *blur)
{
    return valid(s) && s->blur_identity && cup_rt_matches_payload(blur,CUP_OPENING_BLUR_GAMMA,20u) &&
        cup_u_is_registered_component(blur,CUP_OPENING_BLUR_GAMMA) && shader_known(s,s->shader) &&
        word(blur+12u)==(uintptr_t)s->shader;
}

int cup_opening_blur_material_owner_matches(const CupOpeningFxMaterialOwner *s,
    const unsigned char *effect,const unsigned char *material)
{
    return cup_opening_blur_material_owner_has_shader(s,effect) && material &&
        word(effect+16u)==(uintptr_t)material && material_known(s,material) &&
        !cup_u_equal((unsigned char *)material,0);
}

int cup_opening_blur_material_owner_start(CupOpeningFxMaterialOwner *s,unsigned char *blur)
{
    return cup_opening_blur_material_owner_has_shader(s,blur) && cup_opening_blur_start_original(&s->resources,blur)==1 && cup_opening_blur_material_owner_has_shader(s,blur);
}

int cup_opening_blur_material_owner_check(void *context,unsigned char *blur,uint32_t *out)
{
    CupOpeningFxMaterialOwner *s=context;
    uint32_t ready=2;
    if (!out || !cup_opening_blur_material_owner_has_shader(s,blur) || cup_opening_blur_check_resources_original(&s->resources,blur,&ready)!=1 ||
        ready>1u || !cup_opening_blur_material_owner_has_shader(s,blur)) return 0;
    *out=ready;
    return 1;
}

static int effect_ready(const CupOpeningFxMaterialOwner *s,const unsigned char *effect)
{
    if (!valid(s) || !s->identity || !cup_rt_matches_payload(effect,CUP_START_FX_COMPONENT,EFFECT_BYTES) ||
        !cup_u_is_registered_component(effect,CUP_START_FX_COMPONENT)) return 0;
    const uint32_t raw=word(effect+EFFECT_SHADER);
    return !raw || (raw==(uintptr_t)s->shader && shader_known(s,s->shader));
}

int cup_opening_fx_material_owner_start(CupOpeningFxMaterialOwner *s,unsigned char *effect)
{
    return effect_ready(s,effect) && cup_start_fx_start_original(&s->resources,effect)==1 &&
        effect_ready(s,effect);
}

int cup_opening_fx_material_owner_check(void *context,unsigned char *effect,uint32_t *out)
{
    CupOpeningFxMaterialOwner *s=context;
    uint32_t ready=2;
    if (!out || !effect_ready(s,effect) ||
        cup_start_fx_check_resources_original(&s->resources,effect,&ready)!=1 ||
        ready>1u || !effect_ready(s,effect)) return 0;
    *out=ready;
    return 1;
}

int cup_opening_fx_material_owner_render(CupOpeningFxMaterialOwner *s,CupOpeningRenderResources *out)
{
    if (!valid(s) || !s->identity || !out || out->context || out->check) return 0;
    *out=(CupOpeningRenderResources){s,cup_opening_fx_material_owner_check};
    return 1;
}
