"""Recompile original Screen-FX Start, CheckResources and its support/material paths."""
from hashlib import sha256

from . import cuphead_start_fx_initialize_arm as init
from .cuphead_collision_layout import blob, table_name, type_name
from .cuphead_level_scene_lookup_arm import GAME_SHA
from .cuphead_opening_camera_forest import plan
from .cuphead_stage_index import data_directory
from .cuphead_start_fx_shader_source import inventory
from .cuphead_startup_prefab_source import bound_resource
from .cuphead_transform_list_proof import at, exact_body

BODIES=(
    (0x3df,0xd4b,"BlurGamma","CheckResources","200002","17e5d07f7c4aefecb6bac4675a96a096c33abc798e90f23c30e5956ffdb1f0ce",
     {2:0x0600523e,7:0x040016c0,9:0x040016c1,10:0x06005238,11:0x040016c1,16:0x06005241}),
    (0x3e2,0xd56,init.FX,"CheckResources","200002","0148b4c74dc95f3157cc176d9c4e44b8bf0214aece0e3fe587ee8768ff66d477",
     {2:0x0600523e,7:0x040016cc,9:0x040016cd,10:0x06005238,11:0x040016cd,16:0x06005241}),
    (0xce1,0x5238,init.BASE,"CheckShaderAndCreateMaterial","2002124d12809d124d",
     "fb90e71c734cbac7e2b80554d7b52a13dc17e50f6324fba153c57b91842555a8",
     {1:0x0a000163,5:0x0a00022b,9:0x0a0010d1,12:0x0a000163,15:0x0a0010d8,17:0x0a000003,22:0x0a0010d1,
      25:0x06005243,29:0x0a00063e,33:0x0a00063f,35:0x0a000163}),
    (0xce1,0x523d,init.BASE,"Start","200001","4eedb0b5b46e76a6260fbc9eb0447cdd9a9c8dbb774eb59903e433b15188cda7",
     {1:0x0600523c}),
    (0xce1,0x523e,init.BASE,"CheckSupport","20010202","4bf870463157e4c6ca20fb3d9208cc977bbf5edd8840c8bbb01721c184ec8e2c",
     {2:0x040056af,5:0x0a000c55,6:0x040056ad,8:0x0a000ce9,11:0x0a000c60,14:0x040056ae,
      15:0x0a000640,18:0x06005243}),
    (0xce1,0x5241,init.BASE,"ReportAutoDisable","200001",
     "684888c0ebb17f374298b65ee2807526c066094c701bcc7ebbe1c1095f494fc1",{}),
    (0xce1,0x5243,init.BASE,"NotSupported","200001","e3632e4690e3c6a07b3a380ac1aaacd118eb2eb79fdbbe76b31e50f1fcbcf3cb",
     {2:0x0a00022b,5:0x040056af}),
)


def prove(md,audit,sha):
    init.need(sha==GAME_SHA)
    init.prove(md,audit,sha)
    tables=md.game.net.mdtables
    for owner,rid,typename,name,sig,fp,edges in BODIES:
        init.need(type_name(at(tables,"TypeDef",owner))==typename)
        code,_=exact_body(md.game,audit,owner,rid,name,sig,edges=edges)
        init.need(sha256(b"".join(i.get_bytes() for i in code)).hexdigest()==fp)
    for rid,decl,n,sig in (
        (0x163,"UnityEngine.Object","op_Implicit","000102128205"),
        (0x003,"UnityEngine.Object","op_Equality","000202128205128205"),
        (0x22b,"UnityEngine.Behaviour","set_enabled","20010102"),
        (0x10d1,"UnityEngine.Shader","get_isSupported","200002"),
        (0x10d8,"UnityEngine.Material","get_shader","200012809d"),
        (0x63e,"UnityEngine.Material",".ctor","20010112809d"),
        (0x63f,"UnityEngine.Object","set_hideFlags","2001011183ad"),
        (0xc55,"UnityEngine.SystemInfo","SupportsRenderTextureFormat","00010211815d"),
        (0xce9,"UnityEngine.SystemInfo","get_graphicsShaderLevel","000008"),
        (0xc60,"UnityEngine.SystemInfo","get_supportsComputeShaders","000002"),
        (0x640,"UnityEngine.SystemInfo","get_supportsImageEffects","000002"),
    ):
        ref=at(tables,"MemberRef",rid)
        init.need(table_name(ref.Class)=="TypeRef" and type_name(ref.Class.row)==decl and
                  str(ref.Name)==n and blob(ref.Signature).hex()==sig)
        _,linked,scope=md.resolve_ref(tables,ref.Class.row)
        init.need(scope=="UnityEngine.CoreModule" and any(str(m.row.Name)==n for m in linked.MethodList))

    from .cuphead_playerinput_layout import playerinput_layout_from_metadata
    from .cuphead_stage_managed_storage import RawStorage
    raw=RawStorage(md,sha)
    canon=(playerinput_layout_from_metadata(md,sha),)
    blur=raw.build((init.GAME,"","BlurGamma"),canon)["fields"]
    init.need(tuple((blur[f"0x{rid:08x}"]["offset"],blur[f"0x{rid:08x}"]["signature_hex"])
                    for rid in (0x040016be,0x040016bf,0x040016c0,0x040016c1))==
              ((4,"060c"),(8,"0608"),(12,"0612809d"),(16,"06124d")))
    fields=raw.build((init.GAME,"",init.FX),canon)["fields"]
    init.need(tuple((fields[f"0x{rid:08x}"]["offset"],fields[f"0x{rid:08x}"]["signature_hex"])
                    for rid in (0x040056ad,0x040056ae,0x040056af,0x040016cc,0x040016cd))==
              ((0,"0602"),(1,"0602"),(2,"0602"),(4,"0612809d"),(8,"06124d")))
    return bound_resource(md,audit)


def source_camera(installation,key,md,sha,*,bind_grain=False,lifecycle_methods=None,with_blur=False,bind_blur=False):
    import UnityPy
    from .cuphead_dialoguer_resource import Resources
    if lifecycle_methods is not None:
        from .cuphead_opening_camera_lifecycle import prove as prove_lifecycle
        prove_lifecycle(md,lifecycle_methods,sha)
    data=data_directory(installation)
    resources=Resources(data,UnityPy.load)
    effect,forest=inventory(resources,data,key)
    # Scope to the actual Camera colocated with the original grain component.
    gameobject=resources.read(effect["owner"])
    camera=[]
    for item in gameobject["m_Component"]:
        ref=item["component"]
        link=resources.resolve_pointer(effect["owner"],ref)
        init.need(link["status"] in ("resolved_local","resolved_external"))
        if link.get("target_type")=="Camera":
            camera.append(resources.follow(effect["owner"],ref,"Camera"))
    init.need(len(camera)==1 and resources.follow(camera[0],resources.read(camera[0])["m_GameObject"],
                                                   "GameObject")==effect["owner"])
    receipt=plan(forest["owners"],forest["camera_component"],effect,camera[0],resources.read(camera[0]))
    from .cuphead_opening_camera_forest import clone_plan,emit_clone,emit as emit_forest
    from .cuphead_playerinput_layout import playerinput_layout_from_metadata
    from .cuphead_stage_managed_storage import RawStorage
    from .cuphead_stage_graph import script_header
    raw=RawStorage(md,sha)
    canonical=(playerinput_layout_from_metadata(md,sha),)
    def managed(namespace,name):
        p=raw.build((init.GAME,namespace,name),canonical)["authoritative_component"]
        init.need(p["inherits_verified_engine_monobehaviour"] and p["assembly_sha256"]==sha)
        return p["typedef_token"],p["instance_payload_bytes"]
    clone=clone_plan(resources,forest["owners"],managed)
    header=script_header(resources.reader(effect["component"])[1])
    enabled=header.get("m_Enabled")
    init.need(type(enabled) in (int,bool) and enabled in (0,1))
    text=(emit_forest(receipt)+emit_clone(receipt,clone,bind_grain=bind_grain,bind_blur=bind_blur)).decode("ascii")
    text+=f"\n#define SOURCE_FX_ENABLED {int(enabled)}u\n"
    if with_blur or bind_blur:
        from .cuphead_opening_blur_source import source, emit as emit_blur
        text+=emit_blur(source(resources,data,forest)).decode("ascii")
    return text


def emit():
    return r'''
#include "cuphead_start_fx_resources.h"
#include "cuphead_object_arena.h"
#include "cuphead_opening_grain_source.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_renderer_material.h"

static unsigned char *fx_resources_ref(const unsigned char *p)
{
    uint32_t word=(uint32_t)p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);
    return (unsigned char *)(uintptr_t)word;
}

#define FX_OK(operation,...) (s->operation(s->context,__VA_ARGS__)==1 && g==cup_rt_generation())
#define FX_BOOL(operation,out,...) (FX_OK(operation,__VA_ARGS__,out) && *(out)<=1u)

typedef int (*FxEnable)(const CupStartFxInitialize *,unsigned char *,uint32_t);

static int fx_resources_unsupported(const CupStartFxResources *s,unsigned char *effect,uint32_t g,FxEnable enable)
{
    if (!enable(s->lifecycle,effect,0u) || g!=cup_rt_generation()) return 0;
    effect[2]=0u;
    return 1;
}
static int fx_resources_support(const CupStartFxResources *s,unsigned char *effect,uint32_t g,FxEnable enable)
{
    uint32_t hdr=2u,compute=0u,image=2u;
    int32_t level=0;
    effect[2]=1u;
    if (!FX_BOOL(supports_render_texture_format,&hdr,2u)) return 0;
    effect[0]=(unsigned char)hdr;
    if (!FX_OK(graphics_shader_level,&level) ||
        (level>=50 && (!FX_OK(supports_compute_shaders,&compute) || compute>1u))) return 0;
    effect[1]=(unsigned char)compute;
    if (s->lifecycle->supports_image_effects(s->lifecycle->context,&image)!=1 ||
        g!=cup_rt_generation() || image>1u) return 0;
    /* Original CheckResources discards the bool returned by CheckSupport(false). */
    return image || fx_resources_unsupported(s,effect,g,enable);
}

static int fx_resources_material(const CupStartFxResources *s,unsigned char *effect,uint32_t g,
                                 unsigned char *shader,unsigned char *existing,unsigned char **out,FxEnable enable)
{
    uint32_t truth=2u,supported=2u,material_live=0u,equal=0u;
    *out=0;
    if (!FX_BOOL(shader_truth,&truth,shader)) return 0;
    if (!truth)
        return enable(s->lifecycle,effect,0u) && g==cup_rt_generation();
    if (cup_rt_typeof(shader)!=CUP_U_OPENING_SHADER_ASSET ||
        !FX_BOOL(shader_supported,&supported,shader)) return 0;
    if (supported) {
        if (s->lifecycle->material_truth(s->lifecycle->context,existing,&material_live)!=1 ||
            g!=cup_rt_generation() || material_live>1u) return 0;
        if (material_live) {
            unsigned char *bound=0;
            if (cup_rt_typeof(existing)!=CUP_U_MATERIAL_INSTANCE ||
                !FX_OK(material_shader,existing,&bound) || !FX_BOOL(shader_equal,&equal,bound,shader)) return 0;
            if (equal) {
                *out=existing;
                return 1;
            }
        }
    }
    if (!FX_BOOL(shader_supported,&supported,shader)) return 0; /* Original second query. */
    if (!supported) return fx_resources_unsupported(s,effect,g,enable);
    unsigned char *material=0;
    if (!FX_OK(material_create,shader,&material) ||
        cup_rt_typeof(material)!=CUP_U_MATERIAL_INSTANCE ||
        !FX_OK(material_hide_flags,material,52u)) return 0;
    if (s->lifecycle->material_truth(s->lifecycle->context,material,&material_live)!=1 ||
        g!=cup_rt_generation() || material_live>1u) return 0;
    if (material_live) *out=material;
    return 1;
}

static int fx_check_resources_bound(const CupStartFxResources *s,unsigned char *effect,uint32_t *ready,
    uint32_t tag,uint32_t size,uint32_t shader_slot,uint32_t material_slot,FxEnable enable)
{
    uint32_t g=cup_rt_generation();
    if (!g || !s || !s->lifecycle || !ready || !s->lifecycle->supports_image_effects ||
        !s->lifecycle->material_truth || !s->supports_render_texture_format ||
        !s->graphics_shader_level || !s->supports_compute_shaders || !s->shader_truth ||
        !s->shader_supported || !s->material_shader || !s->shader_equal ||
        !s->material_create || !s->material_hide_flags ||
        !cup_rt_matches_payload(effect,tag,size) ||
        !cup_u_is_registered_component(effect,tag)) return 0;
    uint32_t enabled;
    if (!cup_u_read_current_behaviour_enabled(effect,&enabled) || !fx_resources_support(s,effect,g,enable)) return 0;
    unsigned char *material=0;
    if (!fx_resources_material(s,effect,g,fx_resources_ref(effect+shader_slot),fx_resources_ref(effect+material_slot),&material,enable) ||
        !cup_rt_store_ref(effect+material_slot,material,CUP_U_MATERIAL_INSTANCE)) return 0;
    /* Original ReportAutoDisable is exactly ret. Read isSupported after storing. */
    if (effect[2]>1u) return 0;
    *ready=effect[2];
    return 1;
}

int cup_start_fx_check_resources_original(void *opaque,unsigned char *effect,uint32_t *ready)
{
    return fx_check_resources_bound(opaque,effect,ready,CUP_START_FX_COMPONENT,96u,4u,8u,
                                    cup_start_fx_set_enabled_original);
}
int cup_opening_blur_check_resources_original(void *opaque,unsigned char *blur,uint32_t *ready)
{
    return fx_check_resources_bound(opaque,blur,ready,CUP_OPENING_BLUR_GAMMA,20u,12u,16u,
                                    cup_opening_blur_set_enabled_original);
}
int cup_opening_blur_start_original(const CupStartFxResources *s,unsigned char *blur)
{
    uint32_t discarded;
    return cup_opening_blur_check_resources_original((void *)s,blur,&discarded);
}

int cup_start_fx_start_original(const CupStartFxResources *s,unsigned char *effect)
{
    uint32_t discarded;
    return cup_start_fx_check_resources_original((void *)s,effect,&discarded);
}
#undef FX_BOOL
#undef FX_OK
'''


def verify_arm11(source,initializer,compiler,*,camera=None,blur=False):
    from .cuphead_player_template_native import run_private_arm11
    clone=("#define VERIFY_ORIGINAL_CAMERA 1\n"+camera) if camera else ""
    mode="#define VERIFY_BLUR 1\n" if blur else ""
    run_private_arm11(source+initializer+clone+mode+r"""
#include "cuphead_unity_create.h"
#ifdef VERIFY_BLUR
#include "cuphead_opening_blur_source.h"
#define TAG CUP_OPENING_BLUR_GAMMA
#define BYTES 20u
#define SHADER_SLOT 12u
#define MATERIAL_SLOT 16u
#define START cup_opening_blur_start_original
#define CHECK cup_opening_blur_check_resources_original
#define SET_ENABLED cup_opening_blur_set_enabled_original
#ifndef VERIFY_ORIGINAL_CAMERA
const CupOpeningBlurSource cup_original_opening_blur_source={0x40000000u,2u,{33}};
#endif
#else
#define TAG CUP_START_FX_COMPONENT
#define BYTES 96u
#define SHADER_SLOT 4u
#define MATERIAL_SLOT 8u
#define START cup_start_fx_start_original
#define CHECK cup_start_fx_check_resources_original
#define SET_ENABLED cup_start_fx_set_enabled_original
#endif
static _Alignas(8) unsigned char arena[32768];
static unsigned char *shader,*material,*fx;
static uint32_t queries,creates,flags,destroys,compute_calls,image=1,shader_live=1,shader_supported=1;
static int32_t level=50;

static int format(void *ctx,uint32_t format_id,uint32_t *out)
{ (void)ctx;if (format_id!=2u || fx[2]!=1u) return 0; *out=1u; return 1; }
static int graphics(void *ctx,int32_t *out)
{ (void)ctx;if (fx[0]!=1u) return 0; *out=level;return 1; }
static int compute(void *ctx,uint32_t *out)
{ (void)ctx; ++compute_calls;*out=1u;return 1; }
static int image_effects(void *ctx,uint32_t *out)
{ (void)ctx; if (fx[1]!=(level>=50)) return 0;*out=image;return 1; }
static int truth(void *ctx,const unsigned char *obj,uint32_t *out)
{ (void)ctx; if (obj!=shader && obj) return 0;*out=obj && shader_live;return 1; }
static int supports(void *ctx,const unsigned char *obj,uint32_t *out)
{ (void)ctx; if (obj!=shader) return 0; ++queries;*out=shader_supported;return 1; }
static int material_truth(void *ctx,const unsigned char *obj,uint32_t *out)
{ (void)ctx; if (obj!=material && obj) return 0;*out=obj && destroys==0;return 1; }
static int material_shader(void *ctx,const unsigned char *obj,unsigned char **out)
{ (void)ctx; if (obj!=material) return 0;*out=shader;return 1; }
static int equals(void *ctx,const unsigned char *a,const unsigned char *b,uint32_t *out)
{ (void)ctx;*out=a==b;return 1; }
static int create(void *ctx,const unsigned char *obj,unsigned char **out)
{ (void)ctx; if (obj!=shader) return 0; ++creates;*out=material=cup_rt_new(CUP_U_MATERIAL_INSTANCE,4u);return *out!=0; }
static int hide(void *ctx,unsigned char *obj,uint32_t value)
{ (void)ctx; if (obj!=material || value!=52u) return 0; ++flags;return 1; }
static int destroy(void *ctx,unsigned char *obj)
{ (void)ctx; if (obj!=material || fx[2]!=1u) return 0; ++destroys;return 1; }
#ifdef VERIFY_BLUR
static int blur_shader(void *ctx,uint32_t g,const uint8_t *key,unsigned char **out)
{
    if (ctx!=shader || g!=cup_rt_generation() || !out) return 0;
    for (unsigned i=0;i<32;++i)
        if (key[i]!=cup_original_opening_blur_source.shader_key[i]) return 0;
    *out=shader;
    return 1;
}
#endif
int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
#ifdef VERIFY_ORIGINAL_CAMERA
    const CupOpeningCameraForestPlan *p=&cup_original_opening_camera_forest;
    unsigned char *owners[p->owner_count],*components[p->component_count];
    CupOpeningCameraComponents cam;
    if (!cup_original_opening_camera_materialize(cup_rt_generation(),owners,p->owner_count,
          components,p->component_count,&cam)) return 2;
#ifdef VERIFY_BLUR
    for (uint32_t i=0;i<p->component_count;++i)
        if (cup_rt_typeof(components[i])==TAG) {
            if (fx) return 2;
            fx=components[i];
        }
    if (!fx) return 2;
    const CupAuthoredBehaviour authored={fx,TAG,1u};
#else
    fx=cam.effect;
    const CupAuthoredBehaviour authored={fx,TAG,SOURCE_FX_ENABLED};
#endif
#else
    unsigned char *go=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4),*tr=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    fx=cup_rt_new(TAG,BYTES);
    if (!go || !tr || !fx || !cup_u_register(go,go) || !cup_u_register(tr,go) ||
        !cup_u_register(fx,go) || !cup_u_publish_transform_parent(tr,0,CUP_NATIVE_TRANSFORM) ||
        !cup_u_publish_gameobject_active_self(go,1)) return 2;
    const CupAuthoredBehaviour authored={fx,TAG,1u};
#endif
    const CupStartFxInitialize lifecycle={0,image_effects,material_truth,destroy,0};
    const CupStartFxResources svc={0,&lifecycle,format,graphics,compute,truth,supports,material_shader,
                                   equals,create,hide};
    shader=cup_rt_new(CUP_U_OPENING_SHADER_ASSET,32u);
    unsigned char *fx_owner=0;
    uint32_t enabled=9;
#ifdef VERIFY_BLUR
    uint32_t rejected=77u;
    if (!shader || cup_start_fx_check_resources_original((void *)&svc,fx,&rejected) ||
        rejected!=77u || cup_opening_blur_hydrate(cup_rt_generation(),fx,
            &cup_original_opening_blur_source,blur_shader,shader)) return 10;
    for (unsigned i=0;i<32;++i) shader[i]=cup_original_opening_blur_source.shader_key[i];
    if (!cup_opening_blur_hydrate(cup_rt_generation(),fx,&cup_original_opening_blur_source,blur_shader,shader) ||
        cup_opening_blur_hydrate(cup_rt_generation(),fx,&cup_original_opening_blur_source,blur_shader,shader) ||
        fx_resources_ref(fx+SHADER_SLOT)!=shader) return 11;
    for (unsigned i=0;i<4;++i)
        if (fx[4+i]!=(unsigned char)(cup_original_opening_blur_source.blur_size>>(8u*i)) ||
            fx[8+i]!=(unsigned char)(cup_original_opening_blur_source.iterations>>(8u*i))) return 12;
#endif
    if (!shader ||
#ifndef VERIFY_BLUR
        !cup_rt_store_ref(fx+SHADER_SLOT,shader,CUP_U_OPENING_SHADER_ASSET) ||
#endif
#ifndef VERIFY_ORIGINAL_CAMERA
        !cup_u_restore_authored_behaviour_batch(cup_rt_generation(),&authored,1u) ||
#endif
        !cup_u_read_authored_behaviour_enabled(fx,&enabled) || enabled!=authored.enabled ||
        !cup_u_read_component_gameobject(fx,&fx_owner) ||
        !cup_u_publish_gameobject_active_self(fx_owner,1u) ||
        !SET_ENABLED(&lifecycle,fx,1u)) return 3;
    if (!START(&svc,fx) || queries!=2 || creates!=1 || flags!=1 ||
        fx_resources_ref(fx+MATERIAL_SLOT)!=material || fx[0]!=1 || fx[1]!=1 || fx[2]!=1) return 4;
    uint32_t ready=9;
    level=49;
    if (!CHECK((void *)&svc,fx,&ready) || ready!=1 ||
        queries!=3 || creates!=1 || compute_calls!=1 || fx[1]!=0) return 5;
    shader_supported=0;
    if (!CHECK((void *)&svc,fx,&ready) || ready!=0 || queries!=5 ||
        destroys!=1 || fx_resources_ref(fx+MATERIAL_SLOT)!=0 ||
        !cup_u_read_current_behaviour_enabled(fx,&enabled) || enabled) return 6;
    if (!SET_ENABLED(&lifecycle,fx,1u)) return 7;
    shader_live=0;
    if (!CHECK((void *)&svc,fx,&ready) || ready!=1 || queries!=5 ||
        destroys!=1 || fx_resources_ref(fx+MATERIAL_SLOT)!=0 ||
        !cup_u_read_current_behaviour_enabled(fx,&enabled) || enabled) return 8;
    image=0;
    if (!CHECK((void *)&svc,fx,&ready) || ready!=0 || queries!=5) return 9;
    return 0;
}
""",compiler,extra_sources=(("cuphead_opening_camera_forest.c","cuphead_prefab_materialize.c",
                             "cuphead_prefab_reference_boot.c","cuphead_managed_string.c",
                             "cuphead_unity_scene_view_state.c") if camera else ())+
                             (("cuphead_opening_blur_source.c",) if blur else ()))
