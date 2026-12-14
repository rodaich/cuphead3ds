"""Exact original managed TransformExtensions with an explicit provider fixture."""
import copy
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

try:
    from . import test_cuphead_fixed_time as arm
    from .test_cuphead_nullable_float import CORE, GAME, CLR, TRANSFORM, VECTOR3, nullable_member
    from .cuphead_arm11_aot import Unsupported, audit_transform_reset_constants, nullable_world_position_member, read_methods
except ImportError:
    import test_cuphead_fixed_time as arm
    from test_cuphead_nullable_float import CORE, GAME, CLR, TRANSFORM, VECTOR3, nullable_member
    from cuphead_arm11_aot import Unsupported, audit_transform_reset_constants, nullable_world_position_member, read_methods

NATIVE = Path(__file__).resolve().with_name("native")


class TransformHelperTests(unittest.TestCase):
    def test_rejects_wrong_setter_scope_and_overload(self):
        euler = dict(kind="metadata_token",table="MemberRef",rid=0x493,symbol="UnityEngine.Transform::set_eulerAngles",
                     signature_hex="2001011121",scope_assembly="UnityEngine.CoreModule",scope_public_key_token="")
        self.assertEqual(nullable_world_position_member(euler),"set_eulerAngles")
        for patch in (dict(rid=0x17c),dict(scope_assembly="Other"),dict(signature_hex="200101112d")):
            self.assertIsNone(nullable_world_position_member(dict(euler,**patch)))

    def test_original_reset_and_euler_on_arm11(self):
        audit, cc = os.getenv("CUPHEAD_PRIVATE_AUDIT"), os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC")
        folder = Path(audit)
        log = folder/"CUPHEAD-MANAGED-METHODS.jsonl"
        canonical = log.is_file()
        if not canonical:
            log = folder/"methods.jsonl"
        game = read_methods(log,GAME)
        core = read_methods(log,CORE)
        clr = read_methods(log,CLR)
        # Legacy fixtures predate scoped operand exports. The private original-source
        # CI uses the current scanner and must not synthesize missing metadata.
        if not canonical:
            euler = game[0x06000a1a]
            for i in euler["instructions"]:
                op = i.get("operand")
                if isinstance(op,dict) and op.get("symbol") in ("::get_HasValue","::get_Value"):
                    expected = nullable_member(op["symbol"][2:])
                    self.assertEqual((op["rid"],op["signature_hex"]),(expected["rid"],expected["signature_hex"]))
                    for k,v in expected.items():
                        op.setdefault(k,v)
        type_path = folder/("CUPHEAD-MANAGED-TYPE-INDEX.json" if canonical else "types.json")
        types = json.loads(type_path.read_text())
        classes = [c for c in types["classes"]
                   if (c["assembly"],c["full_name"]) in ((CORE,"UnityEngine.Vector3"),(CLR,"System.Nullable`1"))]
        ext = {TRANSFORM:"UnityEngine.Transform",VECTOR3:"UnityEngine.Vector3"}
        if canonical or "type_references" in types:
            refs = [r for r in types["type_references"] if r["assembly"] == GAME
                    and r["metadata_token"] in (TRANSFORM,VECTOR3,"0x0100009c")]
        else:
            classes = [dict(c,layout_kind=c.get("layout_kind","sequential")) for c in classes]
            refs = [dict(assembly=GAME,metadata_token=t,full_name=n,scope_assembly="UnityEngine.CoreModule")
                    for t,n in ext.items()]
            refs.append(dict(assembly=GAME,metadata_token="0x0100009c",full_name="System.Nullable`1",
                             scope_assembly="mscorlib",scope_public_key_token="b77a5c561934e089"))
        index = dict(classes=classes,type_references=refs)
        core_targets = [0x060008c4,0x060008f2,0x060008f3,0x06000908]
        raw = {t:core[t] for t in core_targets}
        self.assertEqual(audit_transform_reset_constants(index,raw),
                         {"zero":(0,0,0),"one":(0x3f800000,)*3})
        changed = copy.deepcopy(raw)
        changed[0x06000908]["instructions"][4]["operand"]["rid"] += 1
        with self.assertRaisesRegex(Unsupported,"static initializer"):
            audit_transform_reset_constants(index,changed)
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            (work/"types.json").write_text(json.dumps(index))
            records = [game[t] for t in (0x06000a11,0x06000a13,0x06000a15,0x06000a17,0x06000a1a)]
            records += list(raw.values())+[clr[t] for t in (0x060006b3,0x060006b4,0x060006b5)]
            (work/"methods.jsonl").write_text("".join(json.dumps(r)+"\n" for r in records))
            layout = dict(assembly=GAME,fields={},ref_types={TRANSFORM:ext[TRANSFORM]},external_types=ext,
                          value_types={VECTOR3:12},unity_registry=True,nullable_float=True,transform_helpers=True)
            (work/"layout.json").write_text(json.dumps(layout))
            subprocess.run([sys.executable,str(Path(__file__).resolve().parents[1]/"builder_cli.py"),"cuphead","arm11-aot",
                            str(work/"methods.jsonl"),"--type-index",str(work/"types.json"),"--layout",str(work/"layout.json"),
                            "--method","0x06000a17","--method","0x06000a1a","--cc",cc,
                            "--output",str(work/"helpers.o")],check=True)
            (work/"main.c").write_text("""
#include <stdint.h>
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#define CHECK(p) do {if (!(p)) return __LINE__;} while (0)
#define TRANSFORM 0x02fffffeu
typedef struct {uint32_t value,present;} Nullable;
extern void cup_aot_06000a17(unsigned char *);
extern void cup_aot_06000a1a(unsigned char *,Nullable,Nullable,Nullable);
static _Alignas(8) unsigned char arena[512];
static unsigned char *active;
static unsigned calls;
static uint32_t world_euler[3] = {0x41200000u,0x41a00000u,0x41f00000u};
int cup_u_read_transform_euler_angles(const unsigned char *tr,uint32_t xyz[3]) {
    if (tr!=active) return 0;
    for (unsigned i=0;i<3;++i) xyz[i]=world_euler[i];
    return 1;
}
int cup_u_set_transform_euler_angles(unsigned char *tr,const uint32_t xyz[3]) {
    if (tr!=active || calls<3) return 0;
    for (unsigned i=0;i<3;++i) world_euler[i]=xyz[i];
    ++calls;
    return 1;
}
static int reset(unsigned char *tr,const uint32_t xyz[3],unsigned expected,uint32_t word) {
    if (tr!=active || expected!=calls || xyz[0]!=word || xyz[1]!=word || xyz[2]!=word) return 0;
    ++calls;
    return 1;
}
/* Fixture records exact operations; does not claim Unity TRS propagation. */
int cup_u_set_transform_local_position(unsigned char *tr,const uint32_t xyz[3]) {return reset(tr,xyz,0,0);}
int cup_u_set_transform_local_euler_angles(unsigned char *tr,const uint32_t xyz[3]) {return reset(tr,xyz,1,0);}
int cup_u_set_transform_local_scale(unsigned char *tr,const uint32_t xyz[3]) {return reset(tr,xyz,2,0x3f800000u);}
int main(void) {
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    unsigned char *go=cup_rt_new(0x02ffffffu,4);
    active=cup_rt_new(TRANSFORM,4);
    CHECK(go && active && cup_u_register(go,go) && cup_u_register(active,go));
    cup_aot_06000a17(active);
    CHECK(calls==3);
    Nullable absent={0,0}, negzero={0x80000000u,1}, right_angle={0x42b40000u,1};
    cup_aot_06000a1a(active,absent,negzero,right_angle);
    CHECK(calls==4 && world_euler[0]==0x41200000u && world_euler[1]==0x80000000u && world_euler[2]==0x42b40000u);
    cup_aot_06000a1a(active,absent,absent,absent);
    CHECK(calls==5 && world_euler[1]==0x80000000u);
    return 0;
}
""")
            (work/"test.ld").write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*shlex.split(cc),"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                            "-ffreestanding","-fno-sanitize=all","-nostdlib","-O2",f"-I{NATIVE}",
                            f"-Wl,-e,main,-T,{work/'test.ld'}",str(work/"helpers.o"),str(work/"main.c"),
                            *[str(NATIVE/n) for n in ("cuphead_object_arena.c","cuphead_unity_objects.c")],
                            "-o",str(work/"test.elf")],check=True)
            arm.FixedTimeTests.run_elf(self,work/"test.elf")
            # Same generated original method, now writing checked native
            # camera transform storage rather than recording setter calls.
            subprocess.run([*shlex.split(cc),"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                            "-ffreestanding","-fno-sanitize=all","-nostdlib","-O2",f"-I{NATIVE}",
                            f"-Wl,-e,main,-T,{work/'test.ld'}",str(work/"helpers.o"),
                            *(str(NATIVE/n) for n in ("cuphead_boot_camera_reset_test.c",
                               "cuphead_boot_camera_reset.c","cuphead_object_arena.c","cuphead_unity_objects.c")),
                            "-o",str(work/"camera.elf")],check=True)
            arm.FixedTimeTests.run_elf(self,work/"camera.elf")
