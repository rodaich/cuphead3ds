"""Execute original Bounds.SetColliderPositions with the explicit native boundary."""
import copy
import os
from pathlib import Path
import shlex
import subprocess
import struct
import sys
import tempfile
import unittest
import json

try:
    from . import test_cuphead_fixed_time as arm
    from .cuphead_arm11_aot import (BOUNDS_ABI as ABI, BOUNDS_DICT_METHODS,
                                    Unsupported, bounds_member, emit_c, EXTERNAL_SCOPES,
                                    read_methods)
except ImportError:
    import test_cuphead_fixed_time as arm
    from cuphead_arm11_aot import (BOUNDS_ABI as ABI, BOUNDS_DICT_METHODS,
                                  Unsupported, bounds_member, emit_c, EXTERNAL_SCOPES,
                                  read_methods)

CORE = "UnityEngine.CoreModule.dll"
GAME = "Assembly-CSharp.dll"
ROOT = 0x06001312
NATIVE = Path(__file__).resolve().with_name("native")


def dictionary_operand(name):
    rid, sig = BOUNDS_DICT_METHODS[name]
    return dict(kind="metadata_token", table="MemberRef", rid=rid, signature_hex=sig,
                scope_assembly="mscorlib", scope_public_key_token="b77a5c561934e089",
                declaring_symbol="System.Collections.Generic.Dictionary`2::" + name,
                owner_type_spec_hex=ABI["spec"])


def fixture_layout():
    marks = (("left",0x1c34,0,"08"), ("right",0x1c35,4,"08"),
             ("top",0x1c36,8,"08"), ("bottom",0x1c37,12,"08"),
             ("colliders",0x1c3c,16,ABI["spec"]))
    fields = {f"0x04{rid:06x}": dict(owner="Bounds", owner_token=ABI["owner"],
               symbol=f"Bounds::{name}", offset=offset, object_size=20, signature_hex="06"+sig)
              for name,rid,offset,sig in marks}
    externals = {ABI[k]: "UnityEngine."+v for k,v in
                 (("rect","Rect"),("box","BoxCollider2D"),("transform","Transform"),
                  ("vec2","Vector2"),("vec3","Vector3"))}
    # Isolated native object layout fixture, not a claim about game's live object.
    return dict(fields=fields,
                ref_types={ABI["owner"]:"Bounds", **{ABI[k]:externals[ABI[k]] for k in ("box","transform")}},
                unity_registry=True, external_types=externals,
                value_types={ABI["rect"]:16,ABI["vec2"]:8,ABI["vec3"]:12},
                bounds_positions=True)



def f32(value):
    return struct.unpack("<f", struct.pack("<f", value))[0]


def original_expected_bits(extents):
    def signed(value):
        return ((value + (1 << 31)) % (1 << 32)) - (1 << 31)
    left, right, top, bottom = extents
    min_x, min_y = f32(signed(-left)), f32(signed(-bottom))
    width, height = f32(f32(right) - min_x), f32(f32(top) - min_y)
    cx = f32(min_x + f32(width * .5))
    cy = f32(min_y + f32(height * .5))
    points = [(f32(signed(-left - 200)), cy), (f32(signed(right + 200)), cy),
              (cx, f32(signed(top + 200))), (cx, f32(signed(-bottom - 200)))]
    return [[struct.unpack("<I", struct.pack("<f", value))[0] for value in xy] for xy in points]


class BoundsPositionsTests(unittest.TestCase):
    def test_dictionary_rejects_scope_type_and_member_mutations(self):
        op = dictionary_operand("ContainsKey")
        self.assertEqual(bounds_member(op), "ContainsKey")
        for patch in (dict(owner_type_spec_hex=ABI["spec"][:-2]+"2d"), dict(scope_assembly="Other"),
                      dict(scope_public_key_token=""), dict(declaring_symbol="Dictionary`2::ContainsKey"),
                      dict(signature_hex="200113011300"),dict(rid=0x7da)):
            self.assertIsNone(bounds_member(dict(op, **patch)))

    def test_actual_original_positions_on_arm11(self):
        audit, cc = os.getenv("CUPHEAD_PRIVATE_AUDIT"), os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC")
        folder = Path(audit)
        log = folder/"CUPHEAD-MANAGED-METHODS.jsonl"
        legacy = not log.is_file()
        if legacy:
            log = folder/"methods.jsonl"
        data = read_methods(log,GAME)[ROOT]
        # Legacy original dump omitted closed generic MemberRef metadata.
        # Add scoped test-only metadata on the same exact audited operands;
        # neither original IL nor operand tokens are rewritten.
        for instruction in data["instructions"]:
            op = instruction.get("operand")
            if isinstance(op,dict) and op.get("symbol") in ("::ContainsKey","::get_Item"):
                scoped = dictionary_operand(op["symbol"][2:])
                self.assertEqual((op["rid"],op["signature_hex"]),(scoped["rid"],scoped["signature_hex"]))
                if legacy:
                    for k,v in scoped.items():
                        op.setdefault(k,v)
                else:
                    self.assertEqual(bounds_member(op), op["symbol"][2:])
        mutation = copy.deepcopy(data)
        init = next(i for i in mutation["instructions"] if i["opcode"] == "initobj")
        init["operand"]["rid"] += 1
        with self.assertRaisesRegex(Unsupported,"exact scoped Rect TypeRef"):
            emit_c({ROOT:mutation},[ROOT],vector2_math=ABI["vec2"], **fixture_layout())
        with tempfile.TemporaryDirectory() as temp:
            work, compiler = Path(temp), shlex.split(cc)
            index_input = folder/"CUPHEAD-MANAGED-TYPE-INDEX.json"
            if legacy:
                index_input = folder/"types.json"
            idx = json.loads(index_input.read_text())
            scope = [dict(r,layout_kind=r.get("layout_kind","sequential")) for r in idx["classes"]
                     if r["assembly"]==CORE and r["full_name"] in
                     ("UnityEngine.Rect","UnityEngine.Vector2","UnityEngine.Vector3")]
            scope += [r for r in idx["classes"] if r["assembly"] == GAME and r["full_name"] == "Bounds"]
            layout = fixture_layout()
            if "type_references" in idx:
                type_refs = idx["type_references"]
            else:
                type_refs = [dict(metadata_token=k, full_name=v, scope_assembly=EXTERNAL_SCOPES[v], assembly=GAME)
                             for k, v in layout["external_types"].items()]
            # Use temporary caller metadata only for legacy verification;
            # production inputs without scoped proof still fail closed.
            index_path = work/"types.json"
            index_path.write_text(json.dumps(dict(classes=scope,type_references=type_refs)))
            layout_path = work/"layout.json"
            layout_path.write_text(json.dumps(dict(layout,assembly=GAME,unity_vector2_math=True)))
            method_path = work/"caller.jsonl"
            method_path.write_text(json.dumps(data) + "\n")
            cli = Path(__file__).resolve().parents[1] / "builder_cli.py"
            command = [sys.executable,str(cli),"cuphead","arm11-aot"]
            subprocess.run([*command,str(method_path),"--layout",str(layout_path),"--type-index",str(index_path),
                            "--method",hex(ROOT),"--cc",cc,"--output",str(work/"game.o")],check=True)
            subprocess.run([*command,str(log),"--assembly",CORE,"--unity-rect-helper","--type-index",str(index_path),
                            "--cc",cc,"--output",str(work/"core.o")],check=True)
            extents = [2, 4, 1, 3]
            real = os.getenv("CUPHEAD_VEGGIES_BOUNDS_JSON")
            if real:
                source = json.loads(Path(real).read_text())
                self.assertEqual((source["scene"], source["script"]), ("level12", "Assembly-CSharp::VeggiesLevel"))
                self.assertEqual(source["boot_enabled_in_original_side_order"], [False, False, False, True])
                extents = source["extents_in_original_field_order"]
                self.assertTrue(isinstance(extents, list) and len(extents) == 4
                                and all(type(v) is int and -(2**31) < v < 2**31 for v in extents))
            stored = ",".join(f"0x{v & 0xffffffff:08x}u" for v in extents)
            expected = ",".join("{" + ",".join(f"0x{v:08x}u" for v in xy) + "}"
                                for xy in original_expected_bits(extents))
            (work/"main.c").write_text("""
#include <stdint.h>
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#include "cuphead_bounds_slots.h"
#define CHECK(p) do {if (!(p)) return __LINE__;} while (0)
#define BOX 0x02fffffcu
#define TRANSFORM 0x02fffffeu
static _Alignas(8) unsigned char arena[2048];
static unsigned calls;
extern void cup_aot_06001312(unsigned char *bounds);
int cup_u_set_transform_position(unsigned char *transform, const uint32_t xyz[3]) {
    /* Explicit test boundary: capture exactly what the untouched original
       caller supplies. No Unity engine TRS propagation is imitated. */
    ++calls;
    return cup_u_publish_transform_world_position(transform, TRANSFORM, xyz);
}
static const uint32_t stored[4] = { EXTENTS };
static const uint32_t expected[4][2] = { EXPECTED };

int main(void) {
    CHECK(cup_rt_bind_arena(arena, sizeof arena));
    unsigned char *bounds = cup_rt_new(0x02000494u,20);
    uint32_t *words = (uint32_t *)bounds;
    CHECK(bounds);
    for (unsigned i=0;i<4;++i) words[i] = stored[i];
    unsigned char *dict = cup_rt_new_bounds_slots();
    CHECK(dict && cup_rt_store_ref(bounds+16,dict,CUP_BOUNDS_SLOTS_TAG));
    cup_aot_06001312(bounds);
    CHECK(calls == 0);
    unsigned char *owners[4], *boxes[4], *transforms[4];
    for (unsigned i=0;i<4;++i) {
        owners[i]=cup_rt_new(0x02ffffffu,4);
        boxes[i]=cup_rt_new(BOX,4);
        transforms[i]=cup_rt_new(TRANSFORM,4);
        CHECK(owners[i] && boxes[i] && transforms[i] && cup_u_register(owners[i],owners[i])
              && cup_u_register(boxes[i],owners[i]) && cup_u_register(transforms[i],owners[i])
              && cup_rt_bounds_slots_add(dict,i,boxes[i]));
    }
    cup_aot_06001312(bounds);
    CHECK(calls == 4);
    for (unsigned i=0;i<4;++i) {
        uint32_t xyz[3];
        CHECK(cup_u_read_transform_world_position(transforms[i],TRANSFORM,xyz));
        CHECK(xyz[0]==expected[i][0] && xyz[1]==expected[i][1] && xyz[2]==0u);
    }
    CHECK(cup_u_finalize_destroy(boxes[1]));
    cup_aot_06001312(bounds);
    CHECK(calls == 7);
    dict = cup_rt_new_bounds_slots();
    CHECK(dict && cup_rt_store_ref(bounds+16,dict,CUP_BOUNDS_SLOTS_TAG)
          && cup_rt_bounds_slots_add(dict,2,0));
    cup_aot_06001312(bounds);
    CHECK(calls == 7);
    return 0;
}
""".replace("EXTENTS", stored).replace("EXPECTED", expected))
            (work/"test.ld").write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*compiler,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                            "-ffreestanding","-fno-sanitize=all","-nostdlib","-O2",f"-I{NATIVE}",
                            f"-Wl,-e,main,-T,{work/'test.ld'}",str(work/"game.o"),str(work/"core.o"),
                            str(work/"main.c"),
                            *[str(NATIVE/n) for n in ("cuphead_bounds_slots.c","cuphead_object_arena.c",
                                                       "cuphead_unity_objects.c")],
                            "-o",str(work/"test.elf")],check=True)
            arm.FixedTimeTests.run_elf(self,work/"test.elf")
