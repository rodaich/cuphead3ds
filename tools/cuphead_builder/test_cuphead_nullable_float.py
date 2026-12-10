"""Original Nullable<float> semantics and the original SetPosition on ARM11."""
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
    from .test_cuphead_vector2_math import method
    from .cuphead_arm11_aot import (Unsupported, NULLABLE_F32_BLOB, NULLABLE_F32_MEMBERS,
                                    audit_nullable_float, nullable_f32_member, emit_c, read_methods)
except ImportError:
    import test_cuphead_fixed_time as arm
    from test_cuphead_vector2_math import method
    from cuphead_arm11_aot import (Unsupported, NULLABLE_F32_BLOB, NULLABLE_F32_MEMBERS,
                                   audit_nullable_float, nullable_f32_member, emit_c, read_methods)

GAME, CORE, CLR = "Assembly-CSharp.dll", "UnityEngine.CoreModule.dll", "mscorlib.dll"
NATIVE = Path(__file__).resolve().with_name("native")
SPEC = NULLABLE_F32_BLOB.hex()
TRANSFORM = "0x01000003"
VECTOR3 = "0x01000008"
SET_POSITION = 0x06000a18


def nullable_member(name):
    rid, sig = NULLABLE_F32_MEMBERS[name]
    return dict(kind="metadata_token", table="MemberRef", rid=rid, signature_hex=sig,
                scope_assembly="mscorlib", scope_public_key_token="b77a5c561934e089",
                declaring_symbol="System.Nullable`1::" + name, owner_type_spec_hex=SPEC)


class NullableFloatTests(unittest.TestCase):
    def test_rejects_different_scope_closed_type_and_out_of_domain_borrow(self):
        m = nullable_member("get_Value")
        self.assertEqual(nullable_f32_member(m),"get_Value")
        for patch in (dict(scope_assembly="Similar"),dict(scope_public_key_token=""),
                      dict(owner_type_spec_hex=SPEC[:-2]+"08"),dict(signature_hex="20000c")):
            self.assertIsNone(nullable_f32_member(dict(m,**patch)))
        row = method(0x0600ff00,"0001"+SPEC+SPEC,[("ldarga.s",0),("ret",)], local="")
        with self.assertRaisesRegex(Unsupported,"address may not escape"):
            emit_c({0x0600ff00:row}, [0x0600ff00], nullable_float=True)

    def test_original_world_position_and_value_constructor_arm11(self):
        audit, cc = os.getenv("CUPHEAD_PRIVATE_AUDIT"), os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC")
        folder = Path(audit)
        log = folder/"methods.jsonl"
        orig = read_methods(log,GAME)[SET_POSITION]
        clr = read_methods(log,CLR)
        clr = {t:clr[t] for t in (0x060006b3,0x060006b4,0x060006b5)}
        for i in orig["instructions"]:
            op = i.get("operand")
            if isinstance(op,dict) and op.get("symbol") in ("::get_Value","::get_HasValue"):
                witness = nullable_member(op["symbol"][2:])
                self.assertEqual((op["rid"],op["signature_hex"]),(witness["rid"],witness["signature_hex"]))
                for k,v in witness.items():
                    op.setdefault(k,v)
        initobj = dict(kind="metadata_token",table="TypeSpec",rid=0x110,symbol="typespec:"+SPEC)
        fixtures = [
            method(0x0600ff00,"0000"+SPEC,[("ldloca.s",0),("initobj",initobj),("ldloc.0",),("ret",)], local="0701"+SPEC),
            method(0x0600ff01,"0001"+SPEC+"0c",[("ldarg.0",),("newobj",nullable_member(".ctor")),("ret",)], local=""),
        ]
        idx = json.loads((folder/"types.json").read_text())
        classes = [dict(r,layout_kind=r.get("layout_kind","sequential")) for r in idx["classes"]
                   if (r["assembly"],r["full_name"]) in ((CORE,"UnityEngine.Vector3"),(CLR,"System.Nullable`1"))]
        externals = {TRANSFORM:"UnityEngine.Transform",VECTOR3:"UnityEngine.Vector3"}
        refs = [dict(assembly=GAME,metadata_token=token,full_name=name,scope_assembly="UnityEngine.CoreModule")
                for token,name in externals.items()]
        refs.append(dict(assembly=GAME,metadata_token="0x0100009c",full_name="System.Nullable`1",
                         scope_assembly="mscorlib",scope_public_key_token="b77a5c561934e089"))
        if "type_references" in idx:
            refs = [r for r in idx["type_references"] if r["assembly"] == GAME and
                    r["metadata_token"] in (TRANSFORM,VECTOR3,"0x0100009c")]
        fixture_index = dict(classes=classes,type_references=refs)
        audit_nullable_float(fixture_index,clr)
        with self.assertRaisesRegex(Unsupported,"missing exact scoped"):
            audit_nullable_float(dict(fixture_index,type_references=[r for r in refs if r["metadata_token"] != "0x0100009c"]),clr)
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            records = [orig,*fixtures,*clr.values()]
            (work/"methods.jsonl").write_text("".join(json.dumps(r)+"\n" for r in records))
            (work/"types.json").write_text(json.dumps(fixture_index))
            layout = dict(assembly=GAME,fields={},ref_types={TRANSFORM:externals[TRANSFORM]},value_types={VECTOR3:12},
                          external_types=externals,unity_registry=True,nullable_float=True)
            (work/"layout.json").write_text(json.dumps(layout))
            subprocess.run([sys.executable,str(Path(__file__).resolve().parents[1]/"builder_cli.py"),"cuphead","arm11-aot",
                            str(work/"methods.jsonl"),"--type-index",str(work/"types.json"),"--layout",str(work/"layout.json"),
                            "--cc",cc,"--output",str(work/"position.o"),
                            *[x for t in (SET_POSITION,0x0600ff00,0x0600ff01) for x in ("--method",hex(t))]],check=True)
            (work/"main.c").write_text("""
#include <stdint.h>
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#define CHECK(p) do {if (!(p)) return __LINE__;} while (0)
#define TRANSFORM 0x02fffffeu
typedef struct { uint32_t value, present; } Nullable;
extern Nullable cup_aot_0600ff00(void), cup_aot_0600ff01(float);
extern void cup_aot_06000a18(unsigned char *, Nullable, Nullable, Nullable);
static _Alignas(8) unsigned char arena[512];
static unsigned position_writes;
int cup_u_set_transform_position(unsigned char *obj, const uint32_t xyz[3]) {
    ++position_writes;
    return cup_u_publish_transform_world_position(obj,TRANSFORM,xyz);
}
int main(void) {
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    unsigned char *obj = cup_rt_new(0x02ffffffu,4), *tr = cup_rt_new(TRANSFORM,4);
    CHECK(obj && tr && cup_u_register(obj,obj) && cup_u_register(tr,obj));
    const uint32_t initial[3] = {0x3f800000u,0x40000000u,0x40400000u};
    CHECK(cup_u_publish_transform_world_position(tr,TRANSFORM,initial));
    Nullable absent = cup_aot_0600ff00(), poszero = cup_aot_0600ff01(0.f);
    Nullable negzero = cup_aot_0600ff01(-0.f), rounded = cup_aot_0600ff01(1.f/3.f);
    CHECK(absent.value==0 && absent.present==0 && poszero.present==1 && poszero.value==0);
    CHECK(negzero.value==0x80000000u && negzero.present==1);
    CHECK(rounded.value==0x3eaaaaabu && rounded.present==1);
    cup_aot_06000a18(tr,absent,poszero,absent);
    uint32_t got[3];
    CHECK(cup_u_read_transform_world_position(tr,TRANSFORM,got));
    CHECK(got[0]==initial[0] && got[1]==0 && got[2]==initial[2]);
    cup_aot_06000a18(tr,negzero,absent,rounded);
    CHECK(cup_u_read_transform_world_position(tr,TRANSFORM,got));
    CHECK(got[0]==0x80000000u && got[1]==0 && got[2]==0x3eaaaaabu);
    cup_aot_06000a18(tr,absent,absent,absent);
    CHECK(cup_u_read_transform_world_position(tr,TRANSFORM,got));
    CHECK(got[0]==0x80000000u && got[1]==0 && got[2]==0x3eaaaaabu && position_writes==3);
    return 0;
}
""")
            (work/"test.ld").write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*shlex.split(cc),"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                            "-ffreestanding","-fno-sanitize=all","-nostdlib","-O2",f"-I{NATIVE}",
                            f"-Wl,-e,main,-T,{work/'test.ld'}",str(work/"position.o"),str(work/"main.c"),
                            *[str(NATIVE/n) for n in ("cuphead_object_arena.c","cuphead_unity_objects.c")],
                            "-o",str(work/"test.elf")],check=True)
            arm.FixedTimeTests.run_elf(self,work/"test.elf")
