"""Execute exact ground center and original gravity decision with controlled objects."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from . import cuphead_arm11_aot as aot, test_cuphead_plane_player_startdead as shared
    from . import test_cuphead_fixed_time as arm
except ImportError:
    import cuphead_arm11_aot as aot
    import test_cuphead_plane_player_startdead as shared
    import test_cuphead_fixed_time as arm

CENTER=0x06003d5d
FIELDS=(
    (0x42d0,"AbstractPlayerController","_collider","061229","0x020009d2",8,12,0x06003b1d),
    (0x44aa,"LevelPlayerController","_motor","0612a87c","0x02000a1d",12,16,0x06003d58),
    (0x44bb,"LevelPlayerMotor","<GravityReversed>k__BackingField","0602","0x02000a1f",0,4,0x06003d86),
)


def cfg(game, *, use_original_getters=True):
    shared_methods,opts=shared.fixture(game)
    shared_methods.pop(0x06004107)
    opts["player_find_proof"].pop("plane_player_startdead")
    opts["player_find_proof"].pop("player_revive_slots")
    methods={t:dict(game[t]) for t in (CENTER,0x06003b1d,0x06003d58,0x06003d86,0x06003d8c)}
    methods.update({t:shared_methods[t] for t in (0x060012c4,0x06000956)})
    opts["base_prefixes"]["0x02000a1d"]="0x020009d2"
    box_ref="0x0100000a"
    opts["external_types"][box_ref]=opts["ref_types"][box_ref]="UnityEngine.BoxCollider2D"
    opts["ref_types"]["0x02000a1f"]="LevelPlayerMotor"
    for rid,owner,name,sig,token,offset,size,getter in FIELDS:
        symbol=owner+"::"+name
        opts["fields"][f"0x04{rid:06x}"]=dict(owner=owner,owner_token=token,symbol=symbol,
                                         signature_hex=sig,offset=offset,object_size=size)
        if not use_original_getters and getter!=0x06003d86:
            body=[dict(opcode="ldarg.0"),dict(opcode="ldfld",
                operand=dict(kind="metadata_token",table="Field",rid=rid,symbol=symbol,declaring_type_token=token)),
                dict(opcode="ret")]
            methods[getter]["instructions"]=[dict(i,offset=j) for j,i in enumerate(body)]
    opts["player_find_proof"]["ground_center_offset"]={
        "method":CENTER,"sites":(0x21ce28,0x21ce3b),"member":0x0a0003b8,"collider_getter":0x06003b1d,
        "wrapper":0x060001e5,"injected":0x060001f9,"gravity_getter":0x06003d8c,
        "vector_bytes":8,"covers_runtime_geometry":False}
    opts["player_find_proof"]["ground_center_vector3"]={
        "zero":0x060008f2,"zero_bits":(0,0,0),"cctor":0x06000908,"ctor":0x060008c4,"add":0x060008fc}
    if use_original_getters:
        exact={f"0x04{rid:06x}":opts["fields"][f"0x04{rid:06x}"] for rid,*_ in FIELDS}
        opts["player_find_proof"]["ground_center_components"]={
            "wrapper":0x06000363,"fast":0x06000362,"fields":exact,"covers_original_registry_materialization":False,
            "slots":{0x06003b1d:dict(site=0x211e06,spec=0x2b000087,field=0x040042d0,result=0x0100000a,
                                     offset=8,payload_bytes=12),
                     0x06003d58:dict(site=0x21cd4c,spec=0x2b000015,field=0x040044aa,result=0x02000a1f,
                                     offset=12,payload_bytes=16)}}
    return methods,opts


class GroundCenterOffsetAotTests(unittest.TestCase):
    @unittest.skipUnless(shared.audit(),"requires authorized original CIL audit")
    def test_compile_center_and_original_gravity_then_run_in_arm11(self):
        game=aot.read_methods(shared.audit(),"Assembly-CSharp.dll")
        methods,opts=cfg(game)
        code=aot.emit_c(methods,[CENTER],**opts)
        self.assertEqual(code.count("if (!cup_u_read_verified_box_collider_offset("),2)
        self.assertIn("cup_aot_06003d8c",code)
        self.assertIn("cup_u_get_component(go,cup_match_box_collider2d)",code)
        self.assertIn("cup_u_get_component(go,cup_match_02000a1f)",code)
        target=next(i for i in methods[CENTER]["instructions"] if i["offset"]==0x21ce4e)
        saved=target["operand"]
        target["operand"]={**saved,"rid":0x3d86}
        try:
            with self.assertRaisesRegex(aot.Unsupported,"original ground center gravity getter changed"):
                aot.emit_c(methods,[CENTER],**opts)
        finally:
            target["operand"]=saved
        cc=os.getenv("ARM11_CC")
        if not cc:
            return
        cc=shlex.split(cc)
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            obj=root/"center.o"; binary=root/"center.elf"; asm=root/"entry.ld"; fixture=root/"entry.c"
            aot.compile_object(code,obj,cc)
            asm.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            fixture.write_text("""
#include "cuphead_unity_physics_state.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_create.h"
#include "cuphead_object_arena.h"

typedef struct { uint32_t w[3]; } Vec3;
extern Vec3 cup_aot_06003d5d(unsigned char*);
static _Alignas(8) unsigned char arena[768];
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *actor=cup_rt_new(0x02000a1du,16u),*motor=cup_rt_new(0x02000a1fu,4u);
    unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4u),*transform=cup_rt_new(CUP_NATIVE_TRANSFORM,4u);
    if (!actor || !motor || !owner || !transform || !cup_u_register(owner,owner) ||
        !cup_u_register(actor,owner)) return 2;
    unsigned char *foreign=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4u);
    if (!foreign || !cup_u_register(foreign,foreign) || !cup_u_add_box_collider_2d(foreign)) return 9;
    /* An earlier same-owner Collider2D that isn't a BoxCollider2D is not T. */
    unsigned char *other_collider=cup_rt_new(0x02fffffdu,4u);
    if (!other_collider || !cup_u_register(other_collider,owner)) return 10;
    Vec3 got=cup_aot_06003d5d(actor);
    if (got.w[0] || got.w[1] || got.w[2]) return 3;
    unsigned char *box=cup_u_add_box_collider_2d(owner);
    if (!box || !cup_u_register(transform,owner) || !cup_u_register(motor,owner)) return 4;
    if (!cup_rt_store_ref(actor,transform,CUP_NATIVE_TRANSFORM)) return 5;
    const uint32_t world[3]={0x41200000u,0x41a00000u,0x41f00000u};
    const uint32_t offset[2]={0x40000000u,0x40400000u};
    if (!cup_u_publish_transform_world_position(transform,CUP_NATIVE_TRANSFORM,world) ||
        !cup_u_publish_box_collider_geometry(box,offset,0u)) return 6;
    got=cup_aot_06003d5d(actor);
    if (got.w[0]!=0x41400000u || got.w[1]!=0x41b80000u || got.w[2]!=0x41f00000u) return 7;
    motor[0]=1;
    got=cup_aot_06003d5d(actor);
    if (got.w[0]!=0x41400000u || got.w[1]!=0x41880000u || got.w[2]!=0x41f00000u) return 8;
    unsigned char *replacement=cup_u_add_box_collider_2d(owner);
    const uint32_t replacement_offset[2]={0x3f800000u,0x3f800000u};
    if (!replacement || !cup_u_publish_box_collider_geometry(replacement,replacement_offset,0u) ||
        !cup_u_finalize_destroy(box)) return 10;
    got=cup_aot_06003d5d(actor);
    if (got.w[0]!=0x41300000u || got.w[1]!=0x41980000u || got.w[2]!=0x41f00000u) return 11;
    return 0;
}
""",encoding="ascii")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                            "-nostdlib","-O2",f"-I{native}",f"-Wl,-e,main,-T,{asm}",str(fixture),str(obj),
                            *[str(native/name) for name in ("cuphead_object_arena.c","cuphead_unity_objects.c",
                                                           "cuphead_unity_physics_state.c")],"-o",str(binary)],check=True)
            arm.FixedTimeTests.run_elf(self,binary)
