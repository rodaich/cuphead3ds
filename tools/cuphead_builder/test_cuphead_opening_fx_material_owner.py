import os
import unittest

from . import cuphead_opening_fx_shader_identity as identity
from . import cuphead_start_fx_initialize_arm as init
from . import cuphead_start_fx_resources_arm as resources
from .cuphead_player_template_native import run_private_arm11


class OpeningFxMaterialTests(unittest.TestCase):
    def test_identity_refuses_ambiguous_pass(self):
        passes=[dict(progVertex=[dict(shader_sha256="11"*32)],
                     progFragment=[dict(shader_sha256="22"*32)]) for _ in range(3)]
        self.assertIn(b"cup_original_opening_shader_identity",identity.emit("33"*32,passes))
        passes[1]["progVertex"].append(passes[1]["progVertex"][0])
        with self.assertRaisesRegex(ValueError,"opening_fx_identity_variant"):
            identity.emit("33"*32,passes)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"needs ARM11 compiler")
    def test_compiled_material_binding_and_original_check_resources(self):
        verify_arm11(os.environ["ARM11_CC"])


def verify_arm11(compiler,private_sources=None,*,camera=None):
    prefix="#define SOURCE_ORIGINAL 1\n" if private_sources else ""
    # Generated vertex and fragment C intentionally share local helper names.
    # Load them as separate translation units in the private fixture instead.
    clone=("#define SOURCE_CAMERA 1\n"+camera) if camera else ""
    run_private_arm11(resources.emit()+init._source()+prefix+clone+r"""
#include "cuphead_opening_fx_material_owner.h"
#include "cuphead_unity_create.h"

static _Alignas(8) unsigned char arena[32768];
static CupOpeningFxMaterialOwner owner;
static unsigned available=1, queries, formats;
#ifdef SOURCE_ORIGINAL
#include "cuphead_opening_quad_vertices.h"
#define grain cup_original_opening_grain_source
#define proof cup_original_opening_shader_identity
#define vert cup_original_opening_cpu_vertices
#define frag cup_original_opening_fragments
#else
static CupOpeningGrainSource grain;
static const CupOpeningFxShaderIdentity proof={
    {64},{{11},{12},{13}},{{21},{22},{23}}
};
static int kernel(const uint32_t *v,const uint32_t *c,CupOpeningFragmentSample f,void *r,uint32_t o[4])
{ (void)v;(void)c;(void)f;(void)r;(void)o;return 0; }
static const CupOpeningFragmentPass vert[]={
    {0,0,0,0,kernel,proof.vertices[0]}, {0,0,0,0,kernel,proof.vertices[1]}, {0,0,0,0,kernel,proof.vertices[2]}
};
static const CupOpeningFragmentPass frag[]={
    {0,0,0,0,kernel,proof.fragments[0]}, {0,0,0,0,kernel,proof.fragments[1]}, {0,0,0,0,kernel,proof.fragments[2]}
};
#endif
static int format(void *ctx,uint32_t f,uint32_t *v)
{ if (ctx!=&owner || f!=2) return 0; ++formats;*v=1;return 1; }
static int graphics(void *ctx,int32_t *v)
{ if (ctx!=&owner) return 0;*v=49;return 1; }
static int image(void *ctx,uint32_t *v)
{ if (ctx!=&owner) return 0;*v=1;return 1; }
static int no_compute(void *ctx,uint32_t *v)
{ (void)ctx;(void)v;__builtin_trap(); }
static int availability(void *ctx,uint32_t g,const CupOpeningFxShaderIdentity *id,uint32_t *v)
{
    unsigned char *unchanged=(unsigned char *)(uintptr_t)1u;
    if (ctx!=&owner || id!=&proof || g!=cup_rt_generation() ||
        cup_opening_fx_material_owner_shader(ctx,g,id->shader,&unchanged) ||
        unchanged!=(unsigned char *)(uintptr_t)1u) return 0;
    ++queries;*v=available;return 1;
}
static int animate(void *ctx,unsigned char *fx,unsigned char *it)
{ (void)ctx;(void)fx;(void)it;__builtin_trap(); }

int main(void)
{
    const CupOpeningFxMaterialBackend backend={&owner,format,graphics,no_compute,image,availability,animate};
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    uint32_t g=cup_rt_generation();
#ifndef SOURCE_ORIGINAL
    grain.shader_slot=4;
    grain.shader_key[0]=64;
#endif
    CupOpeningFragmentPass wrong[]={vert[0],vert[1],vert[2]};
    uint8_t wrong_key[32];
    for (unsigned i=0;i<32;++i) wrong_key[i]=proof.vertices[0][i];
    wrong_key[0]^=1u;
    wrong[0].source_sha256=wrong_key;
    if (cup_opening_fx_material_owner_bind(&owner,g,&proof,&grain,wrong,frag,&backend) || owner.owner) return 2;
#ifdef SOURCE_ORIGINAL
    if (!cup_original_opening_fx_material_owner_bind(&owner,g,&backend)) return 3;
#else
    if (!cup_opening_fx_material_owner_bind(&owner,g,&proof,&grain,vert,frag,&backend)) return 3;
#endif
    unsigned char *shader=0,*second=0;
    if (cup_opening_fx_material_owner_shader(&owner,g,proof.vertices[0],&shader) || shader ||
        !cup_opening_fx_material_owner_shader(&owner,g,grain.shader_key,&shader) ||
        !cup_opening_fx_material_owner_shader(&owner,g,proof.shader,&second) || shader!=second) return 4;
#ifdef SOURCE_CAMERA
    const CupOpeningCameraForestPlan *plan=&cup_original_opening_camera_forest;
    unsigned char *owners[plan->owner_count],*components[plan->component_count],*go=0;
    CupOpeningCameraComponents c={0};
    if (!cup_original_opening_camera_prepare(g,owners,plan->owner_count,components,plan->component_count,
        &c,cup_opening_fx_material_owner_shader,&owner) ||
        fx_resources_ref(c.effect+4)!=shader || !cup_u_read_component_gameobject(c.effect,&go) ||
        !cup_u_publish_gameobject_active_self(go,1)) return 5;
    unsigned char *fx=c.effect;
    const CupAuthoredBehaviour authored={fx,CUP_START_FX_COMPONENT,SOURCE_FX_ENABLED};
#else
    unsigned char *go=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4),*tr=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    unsigned char *fx=cup_rt_new(CUP_START_FX_COMPONENT,96);
    if (!go || !tr || !fx || !cup_u_register(go,go) || !cup_u_register(tr,go) ||
        !cup_u_register(fx,go) || !cup_u_publish_transform_parent(tr,0,CUP_NATIVE_TRANSFORM) ||
        !cup_u_publish_gameobject_active_self(go,1) ||
        !cup_rt_store_ref(fx+4,shader,CUP_U_OPENING_SHADER_ASSET)) return 5;
    const CupAuthoredBehaviour authored={fx,CUP_START_FX_COMPONENT,1u};
#endif
    uint32_t enabled=2;
    if (
#ifndef SOURCE_CAMERA
        !cup_u_restore_authored_behaviour_batch(g,&authored,1) ||
#endif
        !cup_u_read_authored_behaviour_enabled(fx,&enabled) || enabled!=authored.enabled ||
        (authored.enabled && !cup_start_fx_on_enable_original(fx)) ||
        (!authored.enabled && !cup_start_fx_set_enabled_original(&owner.lifecycle,fx,1))) return 6;
    CupOpeningRenderResources render={0};
    uint32_t rejected=99;
    if (!cup_opening_fx_material_owner_render(&owner,&render) || render.context!=&owner ||
        cup_opening_fx_material_owner_render(&owner,&render) ||
        render.check(render.context,go,&rejected) || rejected!=99 ||
        !cup_opening_fx_material_owner_start(&owner,fx) || queries!=2) return 7;
    unsigned char *first=fx_resources_ref(fx+8);
    uint32_t flags=99,ready=99,live=99;
    if (!first || !cup_opening_fx_material_owner_flags(&owner,first,&flags) || flags!=52 ||
        !render.check(render.context,fx,&ready) ||
        !ready || queries!=3 || fx_resources_ref(fx+8)!=first) return 8;
    available=0;
    if (!render.check(render.context,fx,&ready) ||
        ready!=0 || queries!=5 || fx_resources_ref(fx+8) ||
        !owner.lifecycle.material_truth(&owner,first,&live) || live ||
        cup_opening_fx_material_owner_flags(&owner,first,&flags)) return 9;
    available=1;
    if (!cup_start_fx_set_enabled_original(&owner.lifecycle,fx,1) ||
        !render.check(render.context,fx,&ready) || !ready ||
        queries!=7 || !fx_resources_ref(fx+8) || fx_resources_ref(fx+8)==first || formats!=4) return 10;
    if (!cup_rt_bind_arena(arena,sizeof arena) ||
        cup_opening_fx_material_owner_shader(&owner,g,proof.shader,&second) ||
        owner.lifecycle.material_truth(&owner,first,&live)) return 11;
    return 0;
}
""",compiler,extra_sources=("cuphead_opening_fx_material_owner.c",)+
        (("cuphead_opening_fx_material_owner_private.c",)+tuple(private_sources) if private_sources else ())+
        (("cuphead_opening_camera_forest.c","cuphead_prefab_materialize.c","cuphead_prefab_reference_boot.c",
          "cuphead_managed_string.c","cuphead_unity_scene_view_state.c","cuphead_opening_camera_instance.c",
          "cuphead_opening_grain_source.c","cuphead_boot_renderer_setup.c","cuphead_scene_membership.c")
         if camera else ()))
