import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools.cuphead_builder.cuphead_opening_camera_forest import emit, emit_clone, plan
from tools.cuphead_builder.cuphead_opening_grain_source import emit as emit_grain, layout as grain_layout

ROOT=("a",1)
LEAF=("b",1)
WRAPPER=("a",4)
GRAIN=("b",4)
CAMERA=("b",5)

def record(camera=CAMERA):
    def owner(scope,parent,rows):
        return dict(scope=scope,parent=parent,
                    components=[dict(scope=key,kind=kind) for key,kind in rows])
    owners=[owner(ROOT,None,[(("a",2),"Transform"),(WRAPPER,"MonoBehaviour")]),
            owner(LEAF,0,[(("b",2),"Transform"),(GRAIN,"MonoBehaviour"),(CAMERA,"Camera")])]
    return plan(owners,WRAPPER,dict(component=GRAIN,owner=LEAF,site=2),camera,
                {"m_Enabled":1,"orthographic":1,"orthographic size":-0.0,"field of view":50.0,
                 "near clip plane":1.0,"far clip plane":100.0,"m_Depth":-1.0,
                 "m_CullingMask":{"m_Bits":0x80000003}})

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

class OpeningCameraForestTests(unittest.TestCase):
    def test_exact_nested_path_and_no_type_guess(self):
        ids,path,bits=record()
        self.assertEqual(ids,(2,5,1,4,3))
        self.assertEqual(path,((0,0),(1,2)))
        self.assertEqual(bits[2],0x80000000)
        for camera in (WRAPPER,("c",5)):
            with self.assertRaises(ValueError):
                record(camera)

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
        generated=(emit(record())+emit_clone(record(),(source,4,components),bind_grain=True)+
                   emit_grain(slots,authored,bytes([7])+bytes(31))).decode("ascii")
        storage["fields"]["r"]["offset"]=28
        with self.assertRaises(ValueError):
            grain_layout(storage)
        fixture=FIXTURE[:FIXTURE.index("int main")] + CLONE_FIXTURE
        self.check_program(generated+fixture,("cuphead_opening_camera_forest.c","cuphead_unity_scene_view_state.c",
            "cuphead_prefab_materialize.c","cuphead_prefab_reference_boot.c","cuphead_managed_string.c",
            "cuphead_opening_grain_source.c"))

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
