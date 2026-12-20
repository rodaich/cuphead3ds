import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools.cuphead_builder.cuphead_opening_camera_forest import emit, emit_clone, plan, render_words
from tools.cuphead_builder.cuphead_opening_grain_source import emit as emit_grain, layout as grain_layout

from tools.cuphead_builder.cuphead_start_fx_shader_source import emit_setup_layout, emit_camera_asset_slot, ShaderSourceError

ROOT=("a",1)
LEAF=("b",1)
WRAPPER=("a",4)
GRAIN=("b",4)
CAMERA=("b",5)

def render_fields():
    return {"m_ClearFlags":2, "m_TargetDisplay":0,
            "m_BackGroundColor":{"r":-0.0,"g":0.5,"b":1.0,"a":0.25},
            "m_NormalizedViewPortRect":{"x":0.0,"y":0.125,"width":1.0,"height":0.875},
            "m_TargetTexture":{"m_FileID":0,"m_PathID":0}}

def record(camera=CAMERA):
    def owner(scope,parent,rows):
        return dict(scope=scope,parent=parent,
                    components=[dict(scope=key,kind=kind) for key,kind in rows])
    owners=[owner(ROOT,None,[(("a",2),"Transform"),(WRAPPER,"MonoBehaviour")]),
            owner(LEAF,0,[(("b",2),"Transform"),(GRAIN,"MonoBehaviour"),(CAMERA,"Camera")])]
    return plan(owners,WRAPPER,dict(component=GRAIN,owner=LEAF,site=2),camera,
                {"m_Enabled":1,"orthographic":1,"orthographic size":-0.0,"field of view":50.0,
                 "near clip plane":1.0,"far clip plane":100.0,"m_Depth":-1.0,
                 "m_CullingMask":{"m_Bits":0x80000003},**render_fields()})

FIXTURE=r"""
#include "cuphead_opening_camera_forest.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
#include "cuphead_boot_renderer_setup.h"
#include "cuphead_first_start_fx.h"
static _Alignas(8) unsigned char arena[8192];
int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *owners[2]={cup_rt_new(CUP_NATIVE_GAMEOBJECT,4u),cup_rt_new(CUP_NATIVE_GAMEOBJECT,4u)};
    const uint32_t tags[]={CUP_NATIVE_TRANSFORM,CUP_BOOT_RENDERER_CAMERA,
        CUP_NATIVE_TRANSFORM,CUP_START_FX_COMPONENT,CUP_NATIVE_CAMERA};
    unsigned char *c[5];
    for (uint32_t i=0;i<2u;++i)
        if (!cup_u_register(owners[i],owners[i])) return 2;
    for (uint32_t i=0;i<5u;++i) {
        c[i]=cup_rt_new(tags[i],i==4u?CUP_CAMERA_PAYLOAD_BYTES:4u);
        if (!cup_u_register(c[i],owners[i>=2u])) return 3;
    }
    if (!cup_u_publish_transform_parent(c[0],0,CUP_NATIVE_TRANSFORM) ||
        !cup_u_publish_transform_parent(c[2],0,CUP_NATIVE_TRANSFORM)) return 4;
    const uint32_t g=cup_rt_generation();
    CupOpeningCameraComponents out;
    out.camera=c[0];
    const CupOpeningCameraForestPlan *p=&cup_original_opening_camera_forest;
    if (cup_opening_camera_forest_hydrate(p,g,owners,2,c,5,&out) || out.camera!=c[0] ||
        !cup_u_publish_transform_parent(c[2],c[0],CUP_NATIVE_TRANSFORM) ||
        cup_opening_camera_forest_hydrate(p,g+1u,owners,2,c,5,&out)) return 5;
    unsigned char *grain=c[3];
    c[3]=cup_rt_new(CUP_START_FX_COMPONENT,4u);
    if (!cup_u_register(c[3],owners[0]) ||
        cup_opening_camera_forest_hydrate(p,g,owners,2,c,5,&out) || out.camera!=c[0]) return 6;
    c[3]=grain;
    if (!cup_opening_camera_forest_hydrate(p,g,owners,2,c,5,&out) ||
        out.camera!=c[4] || out.effect!=c[3] || out.renderer_camera!=c[1] ||
        cup_opening_camera_forest_hydrate(p,g,owners,2,c,5,&out)) return 5;
    CupCameraAuthoredState got;
    if (!cup_u_read_camera_state(out.camera,&got) || got.enabled!=1 || got.orthographic!=1 ||
        got.orthographic_size!=0x80000000u || got.culling_mask!=0x80000003u) return 6;
    return 0;
}
"""

CLONE_FIXTURE=r"""
static unsigned char *shader;
static int resolve_shader(void *ctx,uint32_t g,const uint8_t *k,unsigned char **out)
{
    if (ctx!=&shader || g!=cup_rt_generation() || k[0]!=7) return 0;
    *out=shader;
    return 1;
}

int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    const uint32_t g=cup_rt_generation();
    unsigned char *owners[2],*components[5];
    CupOpeningCameraComponents out;
    shader=cup_rt_new(CUP_U_OPENING_SHADER_ASSET,CUP_OPENING_SHADER_KEY_BYTES);
    if (!shader || cup_original_opening_camera_prepare(g,owners,1,components,5,&out,resolve_shader,&shader))
        return 2;
    out.camera=shader;
    if (cup_original_opening_camera_prepare(g,owners,2,components,5,&out,resolve_shader,&shader) ||
        out.camera!=shader || components[3][4]!=0) return 4;
    shader[0]=7;
    if (!cup_original_opening_camera_prepare(g,owners,2,components,5,&out,resolve_shader,&shader)) return 5;
    unsigned char *parent=0,*owner=0;
    CupCameraAuthoredState state;
    if (out.camera!=components[4] || out.effect!=components[3] || out.renderer_camera!=components[1] ||
        !cup_u_read_transform_parent(components[2],CUP_NATIVE_TRANSFORM,&parent) || parent!=components[0] ||
        !cup_u_read_component_gameobject(out.camera,&owner) || owner!=owners[1] ||
        !cup_u_read_camera_state(out.camera,&state) || state.orthographic_size!=0x80000000u ||
        out.effect[31]!=128 || out.effect[32]!=1 || out.effect[36]!=255 || out.effect[39]!=255 ||
        cup_opening_grain_hydrate(g,out.effect,&cup_original_opening_grain_source,resolve_shader,&shader))
        return 3;
    return 0;
}
"""

INSTANCE=r"""
#include "cuphead_opening_camera_instance.h"
#include "cuphead_scene_membership.h"
static CupOpeningCameraInstance instance;
static CupBootRendererAwakeState awake;
static unsigned char *aowners[2],*acomponents[5],*prefab,*render_t,*renderer;
static uint32_t activated;
static int order(const CupSceneComponentRow *x,uint32_t n,uint32_t *out,void *ctx)
{
    (void)x;(void)ctx;
    for (uint32_t i=0;i<n;++i) out[i]=i;
    return 1;
}
static int dispatch(void *ctx,uint32_t g,const CupOpeningCameraComponents *x,
    unsigned char *const *o,uint32_t n,unsigned char *const *c,uint32_t cn)
{
    unsigned char *ignored=0;
    const CupTransformPoseWords identity={{0,0,0},{0,0,0,0x3f800000u},{0x3f800000u,0x3f800000u,0x3f800000u}};
    uint32_t wrapper_flag=2,fx_flag=2;
    return cup_u_read_current_behaviour_enabled(x->renderer_camera,&wrapper_flag) && wrapper_flag==1 &&
        cup_u_read_current_behaviour_enabled(x->effect,&fx_flag) && fx_flag==0 &&
        ctx==&instance && n==2 && cn==5 && c[3]==x->effect && o[0]==aowners[0] &&
        !cup_opening_camera_instantiate(&instance,prefab,&ignored) && !ignored &&
        cup_u_scene_membership_world_revision(g)==3 && ++activated==1 &&
        cup_u_publish_complete_world_pose(c[0],&identity);
}
static int parent(void *ctx,unsigned char *c,unsigned char *p)
{
    return ctx==&instance && c==acomponents[0] && p==render_t &&
        cup_u_scene_reparent_subtree_to_persistent_identity(cup_rt_generation(),c,p);
}
/* Source operation sequence fixture, not the original DLL. The bridge must
   call the real native reset gate and only those three checked writes. */
extern int cup_u_set_transform_local_position(unsigned char *,const uint32_t *);
extern int cup_u_set_transform_local_euler_angles(unsigned char *,const uint32_t *);
extern int cup_u_set_transform_local_scale(unsigned char *,const uint32_t *);
void cup_aot_06000a17(unsigned char *t)
{
    const uint32_t zero[3]={0,0,0},one[3]={0x3f800000u,0x3f800000u,0x3f800000u};
    if (cup_u_set_transform_local_position(t,zero) && cup_u_set_transform_local_euler_angles(t,zero))
        (void)cup_u_set_transform_local_scale(t,one);
}
static int resolve_camera(void *ctx,const char *name,uint32_t low,uint32_t high,unsigned char **out)
{
    if (ctx!=&instance || name[0]!='f' || low!=0xfffffffeu || high!=0xffffffffu)
        return 0;
    *out=prefab;
    return 1;
}

static int forbid_destroy(void *ctx,unsigned char *r)
{ (void)ctx;(void)r; return 0; }

int run_instance(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 30;
    const uint32_t g=cup_rt_generation();
    unsigned char *go=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4u);
    render_t=cup_rt_new(CUP_NATIVE_TRANSFORM,4u);
    renderer=cup_rt_new(CUP_BOOT_RENDERER,24u);
    unsigned char *cuphead=cup_rt_new(0x020003edu,8u),*foreign=cup_rt_new(CUP_BOOT_RENDERER,24u);
    prefab=cup_rt_new(CUP_BOOT_RENDERER_CAMERA,8u);
    shader=cup_rt_new(CUP_U_OPENING_SHADER_ASSET,32u);
    if (!go || !render_t || !renderer || !prefab || !shader || !cuphead || !foreign) return 31;
    shader[0]=7;
    const CupTransformPoseWords identity={{0,0,0},{0,0,0,0x3f800000u},{0x3f800000u,0x3f800000u,0x3f800000u}};
    const CupPrefabOwnerBoot owner_row={go,render_t,UINT32_MAX,1u,CUP_U_TRANSFORM_PLAIN,0u,&identity};
    const CupPrefabComponentBoot native_rows[]={{render_t,0},{renderer,0},{cuphead,0}};
    if (!cup_u_register_prefab_structure(&owner_row,1u,native_rows,3u) ||
        !cup_u_publish_monobehaviour_provenance(renderer) ||
        !cup_u_publish_complete_world_pose(render_t,&identity)) return 32;
    const CupSceneMembershipComponent placed[]={{renderer,render_t,0},{render_t,render_t,0},{cuphead,render_t,0}};
    const CupSceneWorldRoot root={render_t,placed,3u};
    unsigned char *owners[]={go},*slots[]={render_t,renderer,cuphead},*flipped[]={renderer,render_t,cuphead},*asset=0;
    if (cup_original_opening_bind_camera_asset(g,owners,1,flipped,3,resolve_camera,&instance,&asset) || asset ||
        !cup_rt_store_ref(cuphead+4,foreign,CUP_BOOT_RENDERER) ||
        cup_original_opening_bind_camera_asset(g,owners,1,slots,3,resolve_camera,&instance,&asset) ||
        asset || camera_reference(renderer+8) || camera_reference(cuphead+4)!=(uint32_t)(uintptr_t)foreign ||
        !cup_rt_store_ref(cuphead+4,0,CUP_BOOT_RENDERER) ||
        !cup_original_opening_bind_camera_asset(g,owners,1,slots,3,resolve_camera,&instance,&asset) ||
        asset!=prefab || camera_reference(cuphead+4)!=(uint32_t)(uintptr_t)renderer ||
        !cup_u_scene_membership_publish_world(g,&root,1,order,0) ||
        !cup_u_scene_membership_mark_persistent(g,go)) return 33;
    const uint32_t revision=cup_u_scene_membership_world_revision(g);
    static const uint8_t excluded[]={0,0,0,0,0};
    static CupOpeningCameraInstanceServices svc;
    const CupBootRendererSetupLayout layout=cup_original_opening_renderer_setup_layout;
    CupOpeningCameraComponents out;
    if (revision!=2u ||
        cup_original_opening_camera_bind_instance(&instance,&svc,prefab,excluded,4,aowners,2,
            acomponents,5,resolve_shader,dispatch,&shader) || svc.plan || instance.owner ||
        !cup_original_opening_camera_bind_instance_split(&instance,&svc,prefab,excluded,5,aowners,2,
            acomponents,5,resolve_shader,&shader,dispatch,&instance) || instance.services!=&svc ||
        svc.context!=&instance || svc.shader_context!=&shader ||
        svc.plan!=&cup_original_opening_camera_forest || svc.prepare!=cup_original_opening_camera_prepare ||
        cup_original_opening_camera_bind_instance(&instance,&svc,prefab,excluded,5,aowners,2,
            acomponents,5,resolve_shader,dispatch,&shader) ||
        cup_opening_camera_instance_read(&instance,&awake,&layout,&out)) return 34;
    if (cup_original_opening_renderer_awake(&instance,&awake,renderer,&instance,0,forbid_destroy) ||
        !cup_original_opening_renderer_awake(&instance,&awake,renderer,&instance,parent,forbid_destroy))
        return activated?36:37;
    if (!cup_opening_camera_instance_read(&instance,&awake,&layout,&out) ||
        out.camera!=acomponents[4] || activated!=1) return 38;
    const CupOpeningCameraRenderAuthored *render=0;
    if (cup_opening_camera_instance_authored_render(&instance,&awake,&layout,out.effect,&render) ||
        render || !cup_opening_camera_instance_authored_render(&instance,&awake,&layout,out.camera,&render) ||
        render->clear_flags!=2u || render->background[0]!=0x80000000u ||
        render->background[3]!=0x3e800000u || render->viewport[1]!=0x3e000000u ||
        render->target_file || render->target_path_low || render->target_path_high) return 39;
    if (!cup_u_finalize_destroy(out.effect) || cup_opening_camera_instance_read(&instance,&awake,&layout,&out) ||
        cup_opening_camera_instance_authored_render(&instance,&awake,&layout,out.camera,&render))
        return 35;
    return 0;
}
"""

PROJECTION=r"""
#include "cuphead_opening_camera_projection.h"
int main(void)
{
    CupCameraAuthoredState s={1,1,0x40000000u,0,0x3f800000u,0x40a00000u,0,7};
    CupTransformPoseWords t={{0x41000000u,0xc0000000u,0x40800000u},
        {0,0,0,0x3f800000u},{0x3f800000u,0x3f800000u,0x3f800000u}};
    CupOpeningOrthoProjection p;
    float clip[4],world[]={12.0f,0.0f,5.0f};
    if (!cup_opening_ortho_projection(&s,&t,0x40000000u,&p) ||
        !cup_opening_ortho_clip(&p,world,clip) ||
        clip[0]!=1.0f || clip[1]!=-1.0f || clip[2]!=-1.0f || clip[3]!=1.0f) return 1;
    t.rotation[2]=0x3f800000u;
    t.rotation[3]=0;
    world[2]=9.0f;
    if (!cup_opening_ortho_projection(&s,&t,0x40000000u,&p) ||
        !cup_opening_ortho_clip(&p,world,clip) ||
        clip[0]!=-1.0f || clip[1]!=1.0f || clip[2]!=0.0f || clip[3]!=1.0f) return 2;
    world[2]=3.0f;
    if (!cup_opening_ortho_clip(&p,world,clip) || clip[2]!=-1.5f) return 3;
    t.rotation[2]=0;
    if (cup_opening_ortho_projection(&s,&t,0x40000000u,&p)) return 4;
    t.rotation[3]=0x3f800000u;
    if (cup_opening_ortho_projection(&s,&t,0x7fc00000u,&p)) return 5;
    t.scale[2]=0x40000000u;
    if (cup_opening_ortho_projection(&s,&t,0x40000000u,&p)) return 6;
    t.scale[2]=0x3f800000u;
    s.orthographic=0;
    if (cup_opening_ortho_projection(&s,&t,0x40000000u,&p)) return 7;
    s.orthographic=1;
    s.far_clip=s.near_clip;
    if (cup_opening_ortho_projection(&s,&t,0x40000000u,&p) || p.half_width!=4.0f) return 8;
    return 0;
}
"""

class OpeningCameraForestTests(unittest.TestCase):
    def test_stock_orthographic_clip_on_tilted_pica_target(self):
        self.check_program(PROJECTION,("cuphead_opening_camera_projection.c",))

    def test_exact_nested_path_and_no_type_guess(self):
        ids,path,bits,render=record()
        self.assertEqual(ids,(2,5,1,4,3))
        self.assertEqual(path,((0,0),(1,2)))
        self.assertEqual(bits[2],0x80000000)
        self.assertEqual(render[:5],(2,0,0,0,0))
        for camera in (WRAPPER,("c",5)):
            with self.assertRaises(ValueError):
                record(camera)

    def test_missing_or_ambiguous_render_fields_fail(self):
        for field in render_fields():
            fields=render_fields()
            del fields[field]
            with self.assertRaises(ValueError):
                render_words(fields)
        fields=render_fields()
        fields["m_TargetTexture"]={"m_FileID":2,"m_PathID":-0x100000002}
        self.assertEqual(render_words(fields)[2:5],(2,0xfffffffe,0xfffffffe))
        fields["m_TargetTexture"]["m_PathID"]=0
        with self.assertRaises(ValueError):
            render_words(fields)
        fields=render_fields()
        fields["m_BackGroundColor"]["g"]=float("nan")
        with self.assertRaises(ValueError):
            render_words(fields)

    def test_native_hydration_keeps_identity_and_binary32(self):
        program=emit(record()).decode("ascii")+FIXTURE
        units=("cuphead_opening_camera_forest.c","cuphead_unity_scene_view_state.c")
        self.check_program(program,units)

    def test_generated_clone_materializes_authored_structure(self):
        pose=((0,0,0),(0,0,0,0x3f800000),(0x3f800000,)*3)
        source=[dict(parent=i-1 if i else None,active=1,layer=i,pose=pose,rect=False,name=name)
                for i,name in enumerate(("root","camera"))]
        components=((0,0x02fffffe,4),(0,0x02000afb,8),(1,0x02fffffe,4),
                    (1,0x020003e2,96),(1,0x02fffff1,28))
        entries=(("shader","0612809d",4),("animated","0602",32),("intensity","060c",28),
                 ("earlyLoopPoint","0608",36),("r","06112d",44),("g","06112d",52),("b","06112d",60))
        storage={"object_sizes":{"0x020003e2":96},"fields":{name:{
            "owner_token":"0x020003e2","symbol":"ChromaticAberrationFilmGrain::"+name,
            "signature_hex":sig,"offset":off} for name,sig,off in entries}}
        slots=grain_layout(storage)
        authored={"intensity":0x80000000,"early":-1,"channels":((0,0),)*3,"animated":1}
        generated=(emit(record())+emit_clone(record(),(source,4,components,((1,0x02000afb,1),(3,0x020003e2,0))),bind_grain=True)+
                   emit_grain(slots,authored,bytes([7])+bytes(31))+
                   emit_setup_layout((24,8,12),(8,0,4))+emit_camera_asset_slot((1,3,1,2),("fixture.assets",-2),(8,4))).decode("ascii")
        for rows in ((),((1,0x02000afb,1),),((1,0x02000afb,1),(1,0x02000afb,0)),
                     ((1,0x02000afb,1),(3,0x020003e2,2)),((1,0x02000afb,1),(4,0x02fffff1,0))):
            with self.assertRaisesRegex(ValueError,"camera_clone_behaviour_plan"):
                emit_clone(record(),(source,4,components,rows),bind_grain=True)
        with self.assertRaises(ShaderSourceError):
            emit_camera_asset_slot((1,3,1,2),("../fixture.assets",-2),(8,4))
        storage["fields"]["r"]["offset"]=28
        with self.assertRaises(ValueError):
            grain_layout(storage)
        fixture=(FIXTURE[:FIXTURE.index("int main")] + CLONE_FIXTURE.replace("int main", "static int clone_case") +
                 INSTANCE + "int main(void) { int r=clone_case(); return r?r:run_instance(); }")
        self.check_program(generated+fixture,("cuphead_opening_camera_forest.c","cuphead_unity_scene_view_state.c",
            "cuphead_prefab_materialize.c","cuphead_prefab_reference_boot.c","cuphead_managed_string.c",
            "cuphead_opening_grain_source.c","cuphead_opening_camera_instance.c",
            "cuphead_boot_renderer_setup.c","cuphead_boot_camera_reset.c","cuphead_scene_membership.c"))

    def check_program(self,program,units):
        compiler=os.getenv("ARM11_CC")
        if compiler:
            from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11
            run_private_arm11(program,compiler,extra_sources=units)
        cc=shutil.which("cc")
        if not cc or os.name=="nt":
            if not compiler:
                self.skipTest("requires host C or ARM11 compiler")
            return
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as d:
            source,exe=Path(d)/"test.c",Path(d)/"test"
            source.write_text(program,encoding="ascii")
            subprocess.run([cc,"-Wall","-Wextra","-Werror","-O2","-std=c11","-no-pie",
                            "-fsanitize=undefined","-I",str(native),str(source),
                            *(str(native/n) for n in (*units,"cuphead_object_arena.c","cuphead_unity_objects.c")),
                            "-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True)
